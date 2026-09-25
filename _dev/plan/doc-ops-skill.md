# doc-ops skill 実装計画

**目的**: 6役(TODO / STATUS / decisions / archive / knowledge / rulings)の割り当てと整理の手順が `skills/doc-ops/` という独立 skill になり、`harness/global/CLAUDE.md` からも `skills/rika-chan/` からも6役の記述が1行も無くなる。
**方式**: grok-ops の先例(d-ah-20260918-006、`_dev/plan/grok-manual-skill.md`)と同型。現物は `git mv` で動かし、移動の瞬間は1 byte も書き換えない(sha256 で確かめる)。新規に書くのは SKILL.md の hot path と gate script だけ。移設で行き先が変わった pointer だけを Phase 5 で明示列挙して直す。rika-chan 側は削除のみ、ただし frontmatter に1つ hook を足して doc-ops 先行を機械で担保する。同じ順序を codex 面でも効かせるが、そちらは skill file に載らない ── codex は skill frontmatter の hook を読まないので、gate は harness が render する設定層(`harness/config/hooks.toml` → `~/.codex/hooks.json`)に1本置く。判定 script は両面で同じ1本。global には引き金1行だけ残す。
**入力 frame**(grill slot table `~/.local/state/agent-harness/grill/.claude-9dc7de5f7a-wAP-p1/state.json`、逐語):
- outcome ── 6役のdocの割り当てが /grok-ops や /herdr-ops と同型の独立した skill になり、global claude.md からも rikachan からも6役の記述が消える。例: rikachan を走らせても6役の話が1行も出ず、6役を見るには先にその skill を使う。
- constraint ── 四役は6役の内側として rikachan から丸ごと外す。reposhape は tree の形の仕事として rikachan に残る。global claude.md に残す記載は「新規決定があった時に skill を使う」の引き金1行だけで、6役の名前も定義も置かない。rikachan への言及も置かない(順序は rikachan 側の hook が担う)。codex 面の順序は skill file ではなく harness が render する設定層に置いた gate 1本が担い、skill 本体は両面で同じ1枚を共有して複製しない。
- out_of_scope ── /grok-ops や /herdr-ops 本体の改修はしない。rikachan 以外のエージェントへの展開もしない(面が claude と codex の2つになっても、対象の agent は rikachan だけ)。codex 用の plugin は作らない。6役の中身(何を TODO に書くか等)の作り直しもしない ── 置き場所を動かすだけ。
- done_criteria ── global claude.md が言語の決まりと引き金1行だけになり、rikachan に6役の記述が無く、6役の手順が独立 skill にある。例: 新規決定を1つ作って skill を使うと、その決定が unit記録として1ファイル落ち、todo の完了行が片づく。例: rikachan を skill なしで走らせると最初の一手で拒まれる ── claude 面と codex 面の両方で。

## Global Constraints

- skill 名は `doc-ops`。実体 `skills/doc-ops/`、`~/.claude/skills/doc-ops` は `scripts/skillctl.py install doc-ops` が張る symlink。owner 発言 said#13「OK」/ said#14「ok」で確定。
- **この計画が新しく書く** model-facing 文書は英語 ── `skills/doc-ops/SKILL.md`(frontmatter と本文)、decisions の新 unit と新 relation、commit message。owner 発言 said#16「英語」は「doc-ops の SKILL.md と reference/ は英語で書く(**Language policy どおり**)」への答えなので、Language policy の両半分がそのまま効く ── 新しく書くものは英語、**既存日本語の英訳はしない**(次項)。**この項は機械が見る** ── `SKILL.md` 全体に「ASCII の外の**字母**を持つ行」が無いことを Phase 1 の `SKILLMD-OK` が、新 unit・新 relation の全行と commit subject を Phase 5 が判定する(約物 `—` `…` は弾かない ── CJK だけを弾くと accent 付きの仏語も Cyrillic も通るため、字母で見る)。**機械が決めるのはここまで** ── 「ASCII の字母だけで書かれている」と「英語である」は同じではないので、ASCII だけで綴れる非英語(romaji、accent を外した仏語・西語、Indonesian など)はこの検査を通る。言語そのものの判定は決定不能なので、検査を足して塞ぐのではなく**塞げないことを書いておく** ── この repo で現に起きる取り違えは日本語混入で、それは字母で捕まる。英語であること自体は、書く側(executor)がこの項を読んで守る。
- **`skills/doc-ops/reference/` の6 file は英語検査の対象にしない。** この計画はそれを**書かない** ── 4 file は `git mv` で 1 byte も変えずに移し(Phase 1 が sha256 で照合)、2 file は既存の節の逐語コピーに見出し1行を足したものだからである。実測: 移す4 file はいずれも日本語の行を含む(`doc-sync.md` 5行、`check_six_roles.py` 41行、`list_six_role_targets.py` 5行、`doc-governance-detail.md` 1行 ── 「ASCII の外の字母を持つ行」の数)。ここに英語を要求すると**英訳することになり**、それは次項の forward-only と、その下の「移動と編集を分ける」に正面から反する。だから reference/ について Acceptance も Validation も言語を見ない ── 見ないことがこの計画の決定である。
- この plan と owner 向け報告は日本語。**この半分に Validation は無く、置けない** ── owner 向けの文は file ではなく、executor が escalation のときと Phase 5 の観測依頼のときに**その場で書く散文**だからである。計画がこれを制約として挙げるのは executor の筆に向けてで、どの Phase の Acceptance にもこの項は入らない。計画 file 自身が日本語であることは、この file が読めばわかる(検査する対象が計画自身なので、計画の中の検査では決められない)。
- 既存日本語の英訳はしない。forward-only(global CLAUDE.md の Language policy)。
- **移動と編集を分ける。** `git mv` した file は移動の commit では1 byte も編集しない(Phase 1 が sha256 で確かめる)。移設で行き先が変わった pointer の書き換えは Phase 5 で、対象行を明示列挙したうえで別 commit にする。中身の規則は書き換えない。
- 6役の規則そのものを書き換えない。節の抽出は逐語コピーで、文言を変えない(足すのは見出し1行だけ)。
- `harness/global/CLAUDE.md` に残すのは Language policy 節と、引き金1行だけ。6役の名前(TODO / STATUS / decisions / archive / knowledge / rulings)も四役の定義も置かない。Language policy 節は1 byte も変えない(Phase 0 が sha256 を取り、Phase 3 が照合する)。
- `skills/rika-chan/` の**生きた面**に「6役」「四役」「four-role」「six role」「doc-sync」「準拠判定」「check_six_roles」の語を残さない。例外は3つで、それ以外は無い:
  1. frontmatter の hook 行 ── Phase 4 が足す `hooks:` block(owner 発言 said#10「rikachanのskill自体にまずこのskillを走らせろというhookを追加する」)。rika-chan 側の command は `python3 $HOME/.claude/skills/rika-chan/reference/doc_ops_gate.py` で、doc-ops の順序 gate を呼ぶ1行である。**この行に `doc-ops` という綴りは現れない** ── 現れるのは `doc_ops_gate.py` で、上の禁止語のどれにも当たらないので `RIKA-CLEAN` の `allow` 表には載らない。ここに例外として数えるのは、6役の持ち分へ繋がる行が rika-chan の生きた面に1行だけ残ることを明示するためで、検査の側に免除を足すためではない。操作する側に `doc-ops` の名が届くのは gate の拒否文(`run the doc-ops skill first`)で、その文言は Phase 4 の probe が逐語で見る(`if "run the doc-ops skill first" not in (r.stderr + r.stdout)`)。block そのものは Phase 4 の `HOOKS-DECLARED` が1字違わず固定する。
  2. `skills/rika-chan/_dev/` ── この skill 自身の append-only 台帳(decisions・凍結 plan)で、書き換えない凍結記録なので生きた面ではない。
  3. `skills/rika-chan/reference/repo-rulings.md` の owner 裁定1行(後述、Phase 2 が逐語で allow する)── owner が自分の言葉で書いた standing will で、文言を書き換えるのは out_of_scope「置き場所を動かすだけ」を越える。これは rika-chan の**走行**が6役を語ることではない(裁定の中身は directory の改名可否、つまり tree の形の話で、reposhape 側に属する)。
  `skills/rika-chan/reference/shape_gate.py` の docstring は例外にしない ── 6役の列挙を落として「doc-ops skill の持ち分」と書き換えれば、禁止の理由を保ったまま語が消える(Phase 2 が実施)。
- `skills/rika-chan/reference/repo-shape.md` の tree 移動の本体(1〜88行)は、四役 governance が repo-docs の持ち分でなくなったことを反映する2箇所(11行目・85行目)を除いて変えない。この1箇所を含む「88行目までの正解」は Phase 0 が sha256 として固定し、Phase 2 が照合する。
- `skills/rika-chan/reference/shape_gate.py` と `detector_rules.py` は `harness/hooks/shape_guard.py` が import する module(`shape_guard.py:34-36` が `REPO` と `GATE_DIR = REPO / "skills" / "rika-chan" / "reference"` を定め `sys.path` に入れ、`shape_guard.py:90` が `from shape_gate import check_skill` する)。この directory から動かさず、**動作するコードは変えない**。移設で行き先が変わった名前を指す comment / docstring / prose の1行書き換えだけは許す ── import path も挙動も触らないため。`detectors.md`・`detect.sh` も同じ扱い ── ただし「変えない」のは**検出器の列**(`grep` の式・判定・処置)で、変えてよいのは移動した pass の名指しと、適用対象欄に書かれた6役語彙の1語(`detectors.md:13` の `four-role docs` → `governance docs`)。適用対象欄を据え置くと `RIKA-CLEAN` の語彙走査が必ず赤にするので、据え置く道は無い。
- `harness/global/CLAUDE.md` を編集したら必ず `python3 scripts/render_harness.py` を走らせる。`harness/generated/AGENTS.md` はこの file の中身を(末尾空白だけ `rstrip()` して)埋め込む tracked generated file で(`render_harness.py:147-152` の `render_global()`)、再 render しないと `scripts/check.py` の第1段 `render_harness.py --check` が落ちる。
- **codex 面の gate は skill file に載らない。** codex は hook を「active config layer の隣」でしか探さない(`~/.codex/hooks.json`、`~/.codex/config.toml` の `[hooks]`、plugin 同梱、企業管理)── skill frontmatter は読まない。加えて codex 自身が bundle している skill validator(`~/.codex/skills/.system/skill-creator/scripts/quick_validate.py:40`)の `allowed_properties = {"name", "description", "license", "allowed-tools", "metadata"}` に `hooks` が無く、未知 key は warning ではなく `return False` である。だから同じ1枚に hook を書けば **claude 面では効き、codex 面ではその skill が validator に弾かれる**。codex 面の gate は `harness/config/hooks.toml` に宣言し、`scripts/render_harness.py` が `codex-hooks.json` へ render する1本が担う。判定 script は両面で同じ `doc_ops_gate.py` ── codex の PreToolUse は stdin の JSON を読んで exit 2 で止める形が Claude Code と同型で、`Tool call blocked by PreToolUse hook: ` を出す(実測 2026-09-24、codex-cli 0.156.1 のバイナリ内 literal)。
- **`harness/config/surfaces.toml` は触らない ── codex の `UserPromptSubmit` は既に宣言済みである。** `:27` が `events = ["SessionStart", "UserPromptSubmit", "Stop", "SubagentStart", "SubagentStop"]` で、この計画が codex 面に置く gate の event はその中に在る。`scripts/render_harness.py:249` は未宣言 event を `surface {surface} does not support hook event {event!r}` で **例外にする**(黙った no-op ではない)ので、宣言が要るかどうかは実際に効く違いだが、ここでは要らない。同 file `:8-14` の註が `PreToolUse` を claude 限定にしている理由は「Codex's hook surface is not the same shape and was **not verified** to carry this event」で、これは今も**この計画の持ち分ではない** ── 実測 2026-09-24 で codex-cli 0.156.1 が `PreToolUse` を現に持つことは判っているが(バイナリ内の `"const": "PreToolUse"` と `PreToolUse hook exited with code 2 but did not write a blocking reason to stderr`)、**この計画はその event を使わない**(Phase 4 の Produces: codex は skill 本文を prompt へ展開してから model を走らせるので、`PreToolUse` に置いた gate は発火しない)。だから註の書き換えも `events` の拡張も行わない ── 触れば、触った理由を説明できない差分が残る。同 file の他の hook(`exec-guard`・`git-gate`・`obs-budget`・`clean-fork`・`heredoc-guard`)も `codex_events = []` のまま1つも触らない。
- commit する path はこの作業のものだけを明示列挙する。`git add -A` しない。
- **走行中にこの計画 file と、計画が呼ぶ検査 script を書き換えない。** `_dev/plan/doc-ops-skill.md` と `_dev/plan/doc-ops-checks/` は Phase 0 の Targets にしかなく、後続 Phase はこれを正典として読む。検査 script を同じ扱いにするのは、そこが判定そのものだから ── 赤を消すために検査を書き換える道は、計画の散文を書き換える道と同じだけ塞ぐ。これは Phase 5 の `COMMITS-OK` と最終 step が、計画 file は blob で、検査 directory は tree の oid で見る ── Phase 0 の commit に在る計画 file と HEAD の計画 file が1 byte でも違えば赤(未 commit の変更だけを見る検査では、書き換えて commit した違反が素通りする。計画 file は Phase 0 の Targets なので、commit 検査の側でも持ち分の中に在る)。だから回復手順が「Targets に足す」「逐語で固定した文言を変える」と言う場面では、計画を編集するのではなく次の2つのどちらかを通る:
  1. **Targets の外の path を足して commit する**のは、その Phase の「When it does not work」がその path の**見つけ方**(どの label の stderr が出したか)を名指しているときに限り許す。足す側は `_dev/plan/doc-ops-skill.observed.md` に `phase <n>: added <path> (found by <label>)` の1行を書き、その path と `observed.md` を同じ commit に入れる。`observed.md` は Phase 2・4・5 の Targets に載っている ── これが「Targets だけを commit する」規則の中で Targets を広げる唯一の道で、広げた事実は必ず file に残る。この計画でその道を持つ Phase は**2つだけ**で、label も固定されている ── Phase 2 の `RIKA-CLEAN` と Phase 5 の `NO-LIVE-OLD-PATH`。検査(`OBSERVED_LABELS`)はこの2つの綴りしか免除として読まない ── 他の Phase で書いても、他の label 名で書いても免除にならない(任意の全大文字語を通すと、`(found by ANYTHING)` の1行で Targets の外の任意の path が commit に載る)。**path も範囲で閉じる**(`OBSERVED_SCOPE`)── 免除できるのはその label が実際に走査する面の path だけで、Phase 2 は `skills/rika-chan/` の下、Phase 5 は凍結記録(`docs/decisions/units/`・`docs/decisions/relations/r-`・`docs/decisions/20`・`docs/archive/`・`_dev/plan/`・`.worktrees/`)の外。out_of_scope の lane(`skills/grok-ops/`・`skills/herdr-ops/`・`contracts/grok-ops`・`contracts/herdr-ops`)と、Phase 3 が byte 単位で形を固定した2 file(`harness/global/CLAUDE.md`・`harness/generated/AGENTS.md`)は、どの label でも免除にならない ── そこは Phase 5 の「When it does not work」が**止めて owner に返す**と決めた先で、1行書いて通す先ではない。
  2. **逐語で固定した文言**(doc-ops の `description` と冒頭1段落と hot path の5手目、両 SKILL.md の `hooks:` block、global の引き金1行、Phase 5 の `QUESTION`)を変える必要が出たら、それは計画の穴 ── **止めて owner に返す**。その文言は Validation が逐語照合しているので、片方だけ変えれば必ず赤になり、両方変えれば計画が自分を検証できなくなる。
- decisions は unit 形式(`docs/decisions/README.md`、freeze pointer あり)。追記は `python3 scripts/new_decision.py unit`(id は書込時の時計から。ディレクトリを読んで採番しない ── d-ah-20260920-123138)。unit の必須 field は `id question choice rejected unknown-then retrigger provenance`(`check_decision_records.py:34` の `UNIT_FIELDS`)に、日付で効く `confirmation` を加えた8つ ── `VERSIONED_UNIT_FIELDS = (("confirmation", "20260731"),)`(`check_decision_records.py:54`)で、`_unit_fields_for()`(`:317`、呼び出しは `:486`)が id の日付 >= 20260731 のとき `confirmation` を足す。この作業の unit は今日の日付なので必ず要る。relation は `id subject type object provenance`(`:60` の `RELATION_FIELDS`)。`provenance` は `model=` を含むこと(`VERSIONED_PROVENANCE_KEYS`)。`d-ah-20260918-004` への `supersedes` relation を1件、別 file で書く。

## Commit

各 Phase は Validation が全部緑になってから、その Phase の **Targets に挙げた path だけ**を `git add` して1 commit にする。`git add -A` も `git add .` も使わない。commit message は英語、1行目は `<type>(doc-ops): <what> (phase N)` の形 ── 前半は この repo の既存 message に倣い、末尾の `(phase N)` は **0 から 5 の Phase 番号**をそのまま書く(例: `feat(doc-ops): extract the six-role reference into a skill (phase 1)`)。**1 Phase = 1 commit**。同じ Phase で直しが要ったら新しい commit を積まず `git commit --amend` に畳む。この規則は Phase 5 の `COMMITS-OK` が実際に見る ── Phase 0 が基線 file を足した commit から HEAD までのうち、この計画の Targets を触る commit の subject を全部この形と英語で照合し、**その commit が載せた path が全部その Phase の Targets に在ること**(判定は Phase ごとの表 `PHASE_TARGETS`。表の中で `docs/decisions/units/` と `docs/decisions/relations/` だけは prefix として読まない ── prefix で読むと、この走行の commit に別 session の record を何件でも載せられる。ここを通れるのは `LEDGER-GREW` が名指したこの走行の unit と relation のちょうど2件だけで、しかも Phase 5 の commit に限る。`skills/doc-ops/reference/` も同じ理由で prefix を畳み、6 file を1つずつ書いてある(`BYTE-IDENTICAL-4` が同じ顔ぶれを file 側でも当てる)。その Phase の「When it does not work」が指示して `_dev/plan/doc-ops-skill.observed.md` に `phase <n>: added <path> (found by <LABEL>)` と書いた path だけは、同じ commit に在ってよい ── 下の1番の道を通った走行が commit 検査で赤くならないようにするため。全 Phase の和で見ると、ある Phase の commit に別の Phase の Target を混ぜても和の中に在るので通ってしまう)を見て、さらに **`(phase N)` が 0〜4 について1本ずつ**在ることを見る(Targets を1つも触らない commit は別 session のものとして素通しする)。件数の下限ではなく Phase ごとの有無を見るのは、「5本以上」だと Phase 2 を2本に割って Phase 3 を打ち忘れても通るため。`(phase N)` を足すもう1つの働きは外来 commit との切り分けで、Phase 4 の `SKILLS-DELTA-DOC-OPS` は「その skill を registry に入れた commit の subject がこの形か」で「この走行のものか」を決める ── 別 session の commit も走行中に打たれれば commit 範囲には入るので、範囲では決まらない。`COMMITS-OK` が走る時点では Phase 5 自身の commit がまだ無いので、Phase 5 は commit を打った**あと**に同じ判定をもう一度単体で走らせる(Phase 5 の最終 step)── これで6本全部が読まれる。

commit 前に `git status --short` を読み、Targets の外の path が staged に入っていないことを目で確かめる。`scripts/git-hooks/pre-commit` が leak-check と decisions ledger の検査を走らせるので、`docs/decisions/` を触る Phase 5 の commit では `check_decision_records.py` が自動で走る。`--no-verify` は使わない。

Phase 0 は基線を読んで書くだけだが、生成する `_dev/plan/doc-ops-skill.baseline.txt` と この plan `_dev/plan/doc-ops-skill.md`、そして計画が呼ぶ検査 `_dev/plan/doc-ops-checks/` は Phase 0 の commit に入れる ── 後続 Phase の検算がこれらを読むため。

各 Phase の Validation が赤で、その Phase の commit がまだ無い場合、戻し方は `git revert` ではなく `git checkout -- <その Phase の Targets>`(追跡済み)と `rm`(新規作成物)。`git revert` は直前の別 Phase の commit を消すので使わない。

## 採らなかった案

- **global CLAUDE.md から Documentation governance 節を完全に消す** ── owner「skillを使うタイミングだけ、globalに記載しておくべきだろう。　私がskill使用を忘れそうだから。」(said#6、逐語 ── 句点のあとに全角空白)。repo 自身の doctrine もこれを支持する: `skills/rika-chan/reference/skill-shape.md:15`「A line needed every session does not fit: it waits for a trigger an always-true need never fires」。引き金1行が global に残るのはこの規則の帰結。
- **引き金を「記録に触る時」にする** ── owner の発言に無い(said#7「引き金は新規決定があった時かな」)。breeder q32 で候補から外した。
- **global に「rikachan の前にも読む」を足す** ── owner「rikachanへの言及は不要」(said#10)。順序は rika-chan 側の hook が担う。
- **rika-chan の SKILL.md 本文に「先に doc-ops を走らせろ」と書く** ── owner「rikachanにそもそも書かない」(said#2)、「hookを追加する」(said#10)。手順文ではなく機構。
- **rika-chan を無改変のまま残す** ── owner「rikachanが6役についてはみないようにしたい」(said#1)。6役の3面(step 0.1、step 2 doc-sync、返り書式の6役検知行)を削る。
- **reposhape パスごと落とす** ── owner said#2「reposhapeをしないということか」に対し、reposhape は tree の形の仕事として残すと確認(constraint 枠)。落とすのは repo-shape.md の「Six-role detection」節(89〜155行)だけ。
- **`doc-governance-detail.md` を削除する** ── `d-ah-20260807-003` で owner が明示的に残した(「流石に欲しいか」)。削除ではなく移設。
- **外部 validator `quick_validate.py` に `hooks` を足す** ── repo の外の vendored upstream script で、agent-harness の version 管理下に無く、upstream 再同期で黙って戻る。戻った事実は `validate --all` が赤になって初めて分かる。owner 選択(said#19「skillctl 側で握りつぶす (推奨)」)は skillctl 側で苦情を絞る方。
- **hook を `~/.claude/settings.json` に置いて validator を避ける** ── owner said#10「rikachanのskill自体にまずこのskillを走らせろというhookを追加する」から外れ、rika-chan を配っても gate が付いてこない。
- **6役の日本語を英訳してから移す** ── out_of_scope「置き場所を動かすだけ」、Language policy は forward-only。
- **marker file を置かず、gate に doc-ops の起動を直接見させる** ── 取れない。PreToolUse hook の payload には「この session で別の skill が起動したか」を示す field が無く(Phase 4 の probe が stdin の field を実測する)、gate は自分が呼ばれた瞬間の情報しか持たない。done_criteria の例2「rikachan を skill なしで走らせると最初の一手で拒まれる」は、**doc-ops を通したかどうか**で振る舞いが変わることを要求しており、そのためには session をまたいで残る記録が要る。marker はその最小の形(1 file、中身は要らない、`~/.local/state/` の下)であって、doc-ops に新しい仕事を足したのではない ── constraint が「順序は rikachan 側の hook が担う」と言うのは**判定**の置き場所の話で、判定の材料まで rika-chan 側に置けという意味には読めない。材料を rika-chan 側に持たせる案(gate が自分で「doc-ops を読んだか」を推測する)は、読んだことの痕跡が無いので実装できない。
- **`registry.toml` の `targets` を `["claude"]` だけにする** ── 取らない。out_of_scope の「rikachan 以外のエージェントへの展開もしない」に触れるように見えるが、実測すると逆になる: `registry.toml` で `rika-chan` は今 `targets = ["claude", "codex"]` を宣言しており、outcome が同型と名指す `grok-ops` と `herdr-ops` も同じ2面。doc-ops は rika-chan から切り出す skill なので、`["claude"]` だけにすると **codex 面(`~/.agents/skills`)の rika-chan が今持っている6役の doc を失う** ── それは展開ではなく取り下げで、置き場所を動かすだけという out_of_scope の但し書きにも反する。同じ2面を宣言することが「面の集合を変えない」唯一の選び方。
- **codex 面に順序 gate を足さず、`SYMLINK-OK`(同じ file が配られること)までで止める** ── 採らない。owner 裁定 said#21「codex 面にも効かせる（grill に戻る）」でこの案は落ち、done_criteria の例2 が「claude 面と codex 面の両方で」に変わった。この案が生きていた条件(owner が codex 面で rika-chan を起動していない)は、その裁定で否定されている。
- **codex 面の gate を plugin に包む** ── 採らない。owner 発言 said#25「ok」が選んだのは render 層1本の方で、out_of_scope が「codex 用の plugin は作らない」を明文で持つ。codex は plugin が skill と hook を同梱できる形を持ち(`codex plugin add|list|marketplace|remove`、manifest は `plugin.json`、雛形 flag は `--with-skills --with-hooks --with-scripts --with-assets --with-mcp --with-apps --with-marketplace`)、それなら gate を rika-chan だけに効かせられて粒度は claude 面と揃う。採らない理由は不可能だからではなく、**repo に新しい成果物が1つ増え、配り方(marketplace か local か)まで決めることになる**から。可視条件: owner が「codex の全 session で gate が走るのが重い」と言ったとき ── そのときこの案に移る。
- **codex 面の gate を「doc-ops を通すまで全 tool 呼び出しを拒む」形にする** ── 採らない。out_of_scope が「面が claude と codex の2つになっても、対象の agent は rikachan だけ」と言うので、rika-chan と無関係な codex session まで doc-ops を要求する形は枠の外。**この計画が採るのは、rika-chan へ手を伸ばした呼び出しだけを拒む形**である。成り立つ根拠は実測(2026-09-24): codex で skill を使うと、最初の一手が SKILL.md を読む shell 呼び出しになり、その command 文字列が path を名指す ── 実際に観測した1本は `sed -n '1,240p' ~/.agents/skills/rika-chan/SKILL.md`(実物は絶対 path。leak-check が home の絶対 path を通さないので `~` に直してある ── 綴りはそれ以外1字も変えていない)(rollout `~/.codex/sessions/2026/09/24/rollout-2026-09-24T18-01-54-01a0d2dd-4eba-7073-9a16-6b5769062b23.jsonl` の `custom_tool_call` と、それに続く `CommandExecution` item の `command` 配列)。codex の rollout には「skill を起動した」という構造化された記録が**無い** ── skill は catalogue(`world_state` と冒頭 message の `- <name>: <description> (file: <path>)` 一覧)として context に入るだけで、使用は普通の file 読みとして現れる。だから判定は綴りで行うしかなく、**綴りで行うことの限界はこの計画が明記する**(Phase 4 の Produces)。

- **移した file の中の旧 path 参照も「触らない」で通す** ── 通らない。移設後も `harness/global/reference/doc-governance-detail.md` を指す行が doc-sync.md に2箇所、抽出2 file(`six-role-rules.md`・`scaffold.md`)に1箇所ずつ、計4箇所残り、どれも存在しない path を指す死んだ参照になる(`doc-governance-detail.md` 自身にこの旧 path は**無い** ── `grep -c` で0。代わりに133行目が rika-chan の `repo-shape.md` と `check_six_roles.py` を指していて、Phase 2 がその節を消すので同じく宛先を失う。`SUBS` 表はこの行を別 entry で直す)。移動と pointer 追従を別 commit に分けて両方やる。

---

### Phase 0: 基線を測って固定する

**Targets**:
- create: `_dev/plan/doc-ops-skill.baseline.txt`
- create: `_dev/plan/doc-ops-skill.baseline.records.txt`
- modify: `docs/TODO.md`(Active 節に1行足すだけ)
- modify: `_dev/plan/doc-ops-skill.md`(この計画 file 自身。後続 Phase の検算が読むので Phase 0 の commit に入れる)
- 既に commit 済み: `_dev/plan/doc-ops-checks/`(計画が呼ぶ検査 script **10本** ── `checkset.py`・`precondition.py`・`baseline.sh`・`phase0.py`〜`phase4.py`・`phase5.py`・`phase5_commits.py`。顔ぶれは `checkset.CHECKS` が1箇所で名指し、`precondition.py` と `CLEAN` がその顔ぶれと**中身**(HEAD との byte 一致)を両方見る ── 顔ぶれだけを守っても、検査を1本**弱めて**から commit すれば以降の凍結はその弱めた姿を正本にしてしまう。`checkset.py` は顔ぶれと label 表を置く共有 module で、それ自身も CHECKS に入る。**凍結は Phase 0 の commit からではなく走行の開始から** ── 走行中に検査を直す正しい道は無く、直す必要が出たならそれは計画の穴なので止めて owner に返す(Global Constraints 1)。**計画は決定を持ち、実装は Target が持つ** ── 検査の中身は読み物ではなく実行物なので、本文に貼らず file にする)
- test: `git status --short`、両 script の `--self-test`、`python3 scripts/check.py`

**Interfaces**:
  - Consumes: なし。
  - Produces: `_dev/plan/doc-ops-skill.baseline.txt` ── 空白区切りの `key ...` 形式、1行1項目、後続 Phase は行番号ではなく第1 field の key で引く。行の形は2通りだけ:
    - 3 field: `sha256 <path> <hex>` ── 4行。`<path>` は移す4 file の**移動前**の path、`<hex>` は小文字16進64字。Phase 1 が `sha256` + path で引く。
    - 3 field: `bytes harness/global/CLAUDE.md <n>` ── 1行。Phase 3 が `bytes` で引き、第3 field を読む。
    - 2 field: `<key> <value>` ── 8行。key は `langpolicy`・`globalhead`(Phase 3)、`reposhapebody`(Phase 2)、`units`・`relations`・`grokops`・`herdrops`(Phase 5)、`todoline`(Phase 5)。いずれも第2 field を読む。
  - Produces: `_dev/plan/doc-ops-skill.baseline.records.txt` ── 現在の名前の一覧。`units/<name>` / `relations/<name>` / `skills/<name>` の3種の行を1行1個、`LC_ALL=C sort` 順で並べたもの。Phase 5 は `units/` `relations/` の集合との差で新規 record を特定し(mtime では特定しない ── checkout が時刻を保存すると古い file が最新に見える)、Phase 4 は `skills/` の集合との差が `doc-ops` ちょうど1つであることを見る(件数ではなく**名前の差**で見るのは、基線を取ったあとに別 session が skill を足しても、増えた名前がそのまま出て判定が壊れないため)。
  - Produces: `docs/TODO.md` の Active にこの作業の1行が在ること(Phase 5 の done_criteria 例1が、この行が片づくことを観測する)。

owner が先行して未 commit の 116 path を commit 済みであることが、この Phase の前提(owner 選択 said#18「先に commit して clean に」)。計画を書いた時点では未 commit で、commit は owner の手番 ── だからこの前提は宣言ではなく、下の step 1 が `PRECONDITION-CLEAN` で実際に見る。

**1. まず何も触っていない状態を確かめる。** この確認は TODO を書く**前**に置く ── 書いたあとでは作業木は必ず汚れていて、確かめたいことが確かめられない。作業木が完全に空であることは求めない: この計画 file 自身は Phase 0 の commit まで未 commit のままなので(Commit 節)、**許すのはその1 path だけ**で、それ以外が1つでも出たら止める。目で読み比べるのではなく、ここで機械に判定させる。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/precondition.py
```

`PRECONDITION-CLEAN` が出なければ Escalation(owner がまだ commit していない)。

**2. `docs/TODO.md` の Active 節に、この作業の行を1行足す**(英語、既存の書式に倣う。この file の見出しは `# Active` / `# Deferred` の**単一 `#`** で、Active 節とは `# Active` から `# Deferred` の直前まで ── 実測。既存の行は全部 `- P<n>: ` で始まるので、それに倣って `P1` を付ける):

```
- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill.
```

これは done_criteria の例1「todo の完了行が片づく」を実地で観測するための対象行で、Phase 5 の doc-ops 走行がこれを decisions へ移して消す。作業開始時点で TODO にこの作業の行が無いことは確認済み(`grep -i 'doc-ops' docs/TODO.md` が空)。

**3. 基線を書く。** tree hash は git が見せる file だけを、**path を含めて** digest する(path を含めないと rename と空 file の追加が見えない)。列挙は `git ls-files --cached --others --exclude-standard` ── 追跡済みに加えて、まだ commit されていない実 file も含み、`.gitignore` が弾く残骸だけが外れる。filesystem を直接歩かないのは、`__pycache__` や `.pytest_cache` が別 session の test 実行で増減して、repo の中身が変わっていないのに hash が動くため(実測: `skills/herdr-ops` は filesystem 上 43 file、git が見せるのは 20 file で、差の23はすべて `.gitignore` 済みの残骸)。Phase 5 の `doc-ops-checks/phase5.py` が、この script と1字違わぬ同じ hash 関数を使う。

```bash
bash _dev/plan/doc-ops-checks/baseline.sh
```

**Acceptance**: 手順1の時点で未 commit なのはこの計画 file 1つだけで、手順3のあとも Targets 以外に未 commit の変更が無く、両 self-test が `ok` を出し、`scripts/check.py` が exit 0。基線 file がちょうど**13行**(第1 field が `sha256` の4行、`bytes` の1行、2 field の8行)で、**13行すべての値が今ここで測り直したものと一致する**(sha256 4件・bytes・langpolicy・globalhead・reposhapebody・todoline・grokops・herdrops・units・relations)。`records.txt` が現在の一覧とちょうど一致する。`docs/TODO.md` の **Active 節の中に**この作業の行が在る。`baseline.records.txt` が sort 済みで、`units/` `relations/` `skills/` の3種がそれぞれ1行以上あり、他の prefix の行が無く、まだ `skills/doc-ops` を含まない。

**Validation**: 検査ごとに自分の失敗だけを持たせ、1つの python process でまとめて走らせる。shell の `&&` 連鎖は最後の command の exit code しか残さないので、前段が落ちても最後の検査が通れば script 全体が exit 0 になる。逆に、1つの `bad` を全検査で共有すると、無関係な検査が落ちただけで最後の label が出なくなる(実測で踏んだ)── label ごとに独立させる。Phase 1〜5 も同じ形。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase0.py
```
期待: exit 0 で、stdout が `CLEAN SELFTEST-1-OK SELFTEST-2-OK CHECK-OK BASELINE-OK RECORDS-OK TODO-PLANTED` の7語ちょうど。落ちた検査があれば stderr に `<label>: <理由>` が並び exit 1(手順1の `PRECONDITION-CLEAN` はこれとは別の、基線を書く**前**の1行)。この顔ぶれと順番は検査 script の末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**Escalation**: 手順1が `PRECONDITION-CLEAN` を出さない ── この計画 file 以外に未 commit の path があり、owner が commit していない。止めて owner に返す(この Phase の唯一の停止条件)。`scripts/check.py` が基線で赤 ── 作業前から壊れているので、この計画の検算が意味を持たない。止めて owner に返す。

**When it does not work**: `doc-ops-checks/phase0.py` の冒頭が `sys.version_info < (3, 11)` で止めたら、そこで**止めて owner に返す** ── Phase 0・1・4 の3つの検査が `registry.toml` を `tomllib` で読んでおり、検査ごとに迂回路を持たせる道は取れない(各検査 script の末尾が `reg == WANT` で検査の顔ぶれを見るので、1つだけ外部 command に差し替えると必ず赤になる)。実測: この機械の `python3` は 3.14.7。`git status --porcelain -z` を使うのは、この repo の git が `:!` pathspec magic を実装していないため(実測: `fatal: Unimplemented pathspec magic '_'`)── 除外は pathspec ではなく python 側の完全一致集合で行う。`git status --porcelain -z` が使えない git ならここに道は無い ── step 1 の `doc-ops-checks/precondition.py` が冒頭で probe して exit 1 で止め、理由と git の message を出す。**行単位の parser に落とさない**: この読み方は step 1・`CLEAN`・Phase 5 の最終掃き出しの3箇所が共有していて、rename record の形が `-z`(`R  new\0old`)と行 mode(`R  old -> new`)で違うため、迂回路を作ると読み方が3箇所で割れる。実測: この機械の git は 2.50.1。(`tomllib` が無い python についてはここには道が無い ── `phase0.py` は冒頭で止まっており、上に書いたとおり owner へ返す。)`scripts/check.py` が無ければ、`CHECK-OK` 自身が その4段(`scripts/check.py:16-19` の逐語 ── `render_harness.py --check`、`skillctl.py validate --all`、`check_decision_records.py`、`-m unittest discover -s tests`)を直接並べる。**散文の側で command を差し替えてはいけない**: 検査 script 末尾の `reg == WANT` が label の顔ぶれを見るので、`CHECK-OK` を外に出した時点で他が全部緑でも exit 1 になる ── だから迂回路は label の中に置いてある。実測: この repo に `scripts/check.py` は在り(837 byte)、4段はその `:16-19` と逐語で一致する。

---

### Phase 1: doc-ops skill package を作る

**Targets**:
- create: `skills/doc-ops/SKILL.md`
- create: `skills/doc-ops/reference/`(directory)
- create: `skills/doc-ops/reference/six-role-rules.md`(`repo-shape.md` 89〜155行の逐語)
- create: `skills/doc-ops/reference/scaffold.md`(`repo-docs.md` 5〜13行の逐語)
- modify: `git mv skills/rika-chan/reference/doc-sync.md skills/doc-ops/reference/doc-sync.md`
- modify: `git mv skills/rika-chan/reference/check_six_roles.py skills/doc-ops/reference/check_six_roles.py`
- modify: `git mv skills/rika-chan/reference/list_six_role_targets.py skills/doc-ops/reference/list_six_role_targets.py`
- modify: `git mv harness/global/reference/doc-governance-detail.md skills/doc-ops/reference/doc-governance-detail.md`
- modify: `registry.toml`(末尾に1 block)
- modify: `scripts/skillctl.py`(`ALLOWED_FRONTMATTER_KEYS` に `"hooks"` を足し、外部 validator の unexpected-key 苦情を許可 key の分だけ落とす helper を足す)
- modify: `tests/test_skillctl.py`(3件の test)
- test: `python3 scripts/skillctl.py validate doc-ops`、`python3 -m unittest tests.test_skillctl`

**Interfaces**:
  - Consumes: Phase 0 の基線 file から `sha256 <path> <hex>` の4行(第2 field が移動**前**の path、第3 field が hex)。
  - Produces: 存在する `skills/doc-ops/SKILL.md`(frontmatter `name: doc-ops`)。存在する `skills/doc-ops/reference/{doc-sync.md,check_six_roles.py,list_six_role_targets.py,doc-governance-detail.md,six-role-rules.md,scaffold.md}`。無い `skills/rika-chan/reference/{doc-sync.md,check_six_roles.py,list_six_role_targets.py}`。無い `harness/global/reference/doc-governance-detail.md`。`registry.toml` の `[skills.doc-ops]`。`scripts/skillctl.py` が frontmatter key `hooks` を通す状態 ── 内側の `ALLOWED_FRONTMATTER_KEYS` と、外部 validator の側の3 helper (`_only_unexpected_allowed_keys` / `_frontmatter_without` / `_revalidate_without`)の**両方**(Phase 4 が両 SKILL.md に `hooks:` を書くのに要る)。外部 validator 側は苦情を捨てるのではなく、許可した key を落とした複製をもう一度通す ── `quick_validate.py` が最初の問題で return するので、捨てるだけだと `hooks:` を持つ skill が外部検査を丸ごとすり抜ける。Phase 2 が rika-chan 側を削り、Phase 3 が global を削り、Phase 4 が hook を足し、Phase 5 が pointer を追従させ install して観測する。

**`skillctl.py` を先に開ける。** Phase 4 が両 SKILL.md に `hooks:` を書くので、その前に2箇所を通す。**2箇所ある** ── 内側の検査と、外部 validator の両方が別々に弾く。

1. `scripts/skillctl.py:77-83` の `ALLOWED_FRONTMATTER_KEYS` は `("name","description","license","allowed-tools","metadata")` で、これ以外の top-level key を `frontmatter key <k> not allowed` として error にする(`skillctl.py:186-187`)。tuple に `"hooks"` を1語足す。入れ子行は `frontmatter_keys` の正規表現 `^([A-Za-z0-9_-]+):\s*`(`skillctl.py:103`)が行頭アンカなので、`  PreToolUse:` のような字下げ行は key として拾われない ── 足すのは `hooks` の1語だけでよい(確認済み)。

2. `skillctl.py:190-203` は `~/.codex/skills/.system/skill-creator/scripts/quick_validate.py` を `/usr/bin/python3` で呼び、非0なら `skill-creator validation: <message>` を error に積む(呼び出しが `:190-200`、判定と append が `:201-203`)。この validator の `allowed_properties`(`quick_validate.py:40`)は上と同じ5つで、`hooks` を含まない。実測:

   ```
   $ /usr/bin/python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py <hooks: を持つ skill>
   Unexpected key(s) in SKILL.md frontmatter: hooks. Allowed properties are: allowed-tools, description, license, metadata, name
   exit=1
   ```

   1. だけを直しても `validate --all` は必ず赤になる。owner の選択(said#19「skillctl 側で握りつぶす (推奨)」)は「skillctl 側で握りつぶす」── validator は repo の外の vendored upstream script で、書き換えても再同期で黙って戻るため。

   **握りつぶすだけでは足りない。** `quick_validate.py` は**最初の問題で `return` する** ── unexpected-key の判定が `:42-48`、name / description / instructions の検査は `:52-115` で、その手前にある。だから `hooks:` を持つ skill について validator が返す message は常に key の苦情1件で、苦情を捨てると**その skill は外部 validator に中身を一度も見てもらえない**。実測(この機械、`/usr/bin/python3`):

   | frontmatter | description | validator の返り |
   | --- | --- | --- |
   | `hooks:` 無し | `Demo skill for tests.` | exit 0 `Skill is valid!` |
   | `hooks:` 無し | `Demo <skill> for tests.` | exit 1 `Description cannot contain angle brackets (< or >)` |
   | `hooks:` 有り | `Demo skill for tests.` | exit 1 `Unexpected key(s) ... hooks.` |
   | `hooks:` 有り | `Demo <skill> for tests.` | exit 1 `Unexpected key(s) ... hooks.` ── **angle bracket は出てこない** |

   だから握りつぶす代わりに、**許可した key だけを落とした複製をもう一度通す**。同じ実測で、4行目の複製は exit 1 `Description cannot contain angle brackets (< or >)` を返す ── 残りの検査が走る。`skillctl.py` に helper を3つ足し(`import tempfile` も足す ── `skillctl.py` の import にまだ無い)、error を積む前に通す:

   ```python
   def _only_unexpected_allowed_keys(message: str):
       """Unexpected-key の苦情で、挙がった key が全部 skillctl の許可リストに在るときだけ
       その key の集合を返す(それ以外は None)。"""
       m = re.match(r"Unexpected key\(s\) in SKILL\.md frontmatter: (.+?)\. Allowed properties are: ",
                    message.strip())
       if not m:
           return None
       keys = {k.strip() for k in m.group(1).split(",")}
       return keys if keys <= set(ALLOWED_FRONTMATTER_KEYS) else None


   def _frontmatter_without(text: str, keys) -> str:
       """frontmatter から top-level key を、入れ子の行ごと落とした SKILL.md を返す。"""
       lines = text.splitlines(keepends=True)
       if not lines or lines[0].strip() != "---":
           return text
       end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
       if end is None:
           return text
       kept, dropping = [], False
       for line in lines[1:end]:
           top = re.match(r"^([A-Za-z0-9_-]+):", line)
           if top:
               dropping = top.group(1) in keys
           if not dropping:
               kept.append(line)
       return "".join([lines[0]] + kept + lines[end:])


   def _revalidate_without(system_python, validator, source, keys) -> str:
       """許可した key だけを落とした複製を validator にもう一度通し、残った苦情を返す
       (無ければ空文字)。複製の directory 名は元と同じにする ── `quick_validate.py` は
       `SKILL.md` しか読まないが、`skillctl` 自身が名前の一致を別に見ているため。"""
       with tempfile.TemporaryDirectory() as tmp:
           copy = Path(tmp) / source.name
           copy.mkdir()
           (copy / "SKILL.md").write_text(
               _frontmatter_without((source / "SKILL.md").read_text(encoding="utf-8"), keys),
               encoding="utf-8")
           again = subprocess.run([str(system_python), str(validator), str(copy)],
                                  text=True, capture_output=True, check=False)
       if not again.returncode:
           return ""
       msg = (again.stdout or again.stderr).strip()
       # 複製でまだ key の苦情が出るなら、落とし切れていない key が在るということ。
       # それは握りつぶしてよい形なので空にする(落とし損ねは下の test が押さえる)。
       return "" if _only_unexpected_allowed_keys(msg) is not None else msg
   ```

   呼び出し側(`skillctl.py:201-203`)は:

   ```python
   if completed.returncode:
       message = (completed.stdout or completed.stderr).strip()
       allowed_extra = _only_unexpected_allowed_keys(message)
       if allowed_extra is not None:
           message = _revalidate_without(system_python, validator, skill.source, allowed_extra)
       if message:
           errors.append(f"skill-creator validation: {message}")
   ```

   握りつぶすのは**この形の苦情だけ**。文面が違えば `re.match` が外れて `None` を返し、従来どおり error になる。挙がった key が1つでも許可リストに無ければ集合の包含が成り立たず、やはり error になる。そして key の苦情だった場合でも、素通しではなく**複製で残りの検査を走らせた結果**が error になる。

`tests/test_skillctl.py` の `SkillctlTest`(`:17`)に test を**3件**足す。どれも `test_allowed_frontmatter_keys_pass`(`:170-182`)に倣い、setUp が作る `demo` の SKILL.md を書き換えて `self.manager.validate()` を見る:

- `test_hooks_frontmatter_key_with_nested_block_passes` ── frontmatter を

```
---
name: demo
description: Demo skill for tests.
hooks:
  PreToolUse:
    - matcher: "*"
      hooks:
        - type: command
          command: echo hi
          once: true
---

# Demo
```

  にして `self.assertNotIn("demo", self.manager.validate())`。入れ子の `PreToolUse:` / `hooks:` / `matcher:` が top-level key として拾われないことも、この1件が同時に押さえる。
- `test_unexpected_key_outside_the_allow_list_still_fails` ── `hooks:` と `compatibility: claude` の両方を置き、`validate(["demo"])` が `demo` を error に載せること。握りつぶしが広がっていないことを押さえる。
- `test_other_skill_creator_complaints_still_surface` ── `description: Demo <skill> for tests.` のように validator が別の理由(angle bracket、`quick_validate.py:85-86`)で弾く SKILL.md を置き、`validate(["demo"])` が `demo` を error に載せること。**同じ test の中で2通り見る**: (a) `hooks:` 無しの SKILL.md ── 従来の経路がそのまま赤になること、(b) **同じ description に `hooks:` を足した** SKILL.md ── こちらも赤になること。(b) が要るのは、`quick_validate.py` が最初の問題で `return` するため: `hooks:` が在ると validator は key の苦情しか返さず、angle bracket は message に出てこない(上の実測表の4行目)。握りつぶすだけの実装だと (a) は赤・(b) は緑になり、**`hooks:` を持つ skill だけが外部検査をすり抜ける**。(b) を赤にできるのは `_revalidate_without` の複製経路だけなので、この1件がその経路を押さえる。この test は `quick_validate.py` が在る機械でしか意味を持たないので、`@unittest.skipUnless(Path("~/.codex/...").expanduser().is_file() and Path("/usr/bin/python3").is_file(), ...)` を付ける。

Validation はこの3件を**名前で**走らせる ── suite 全体を走らせるだけでは、executor が書き忘れても緑になる(Phase 1 の SKILL.md にはまだ `hooks:` が無いので、他に `hooks` 分岐を通る test が1つも無い)。

`git mv` した4 file は、この Phase では1 byte も編集しない(sha256 が Phase 0 と一致すること)。この4 file と下の抽出2 file が抱える旧 path 参照(`harness/global/reference/doc-governance-detail.md`)は Phase 5 が別 commit で直す ── 移動と pointer 追従を混ぜない(Global Constraints)。

`six-role-rules.md` は `skills/rika-chan/reference/repo-shape.md` の 89行目(`## Six-role detection`)から 155行目(file 末尾)までをそのまま写し、先頭に `# Six-role rules` の1行だけ足す。`scaffold.md` は `skills/rika-chan/reference/repo-docs.md` の 5行目(`## 1. Working-doc governance:` の見出し)から 13行目までをそのまま写し、先頭に `# Scaffolding the roles` の1行だけ足す。どちらも本文の語は変えない。機械で作る:

```bash
cd ~/harness/agent-harness
{ echo '# Six-role rules'; sed -n '89,155p' skills/rika-chan/reference/repo-shape.md; } > skills/doc-ops/reference/six-role-rules.md
{ echo '# Scaffolding the roles'; sed -n '5,13p' skills/rika-chan/reference/repo-docs.md; } > skills/doc-ops/reference/scaffold.md
```

`registry.toml` の末尾、最後の `[skills.*]` block の後へ:

```
[skills.doc-ops]
source = "skills/doc-ops"
# the six governance roles. claude writes them; the codex surface (~/.agents/skills) reads the same rules.
targets = ["claude", "codex"]
```

`skills/doc-ops/SKILL.md` は英語。この Phase の frontmatter は `name` と `description` の2つ(`hooks` は Phase 4 が足す)。`description` は下の1行を**逐語で**書く(Validation が1字単位で照合する ── 「こういう趣旨を含む」では検算できない):

```
description: Read after a decision has been reached. Assigns the decision to one of the six governance roles (TODO / STATUS / decisions / archive / knowledge / rulings) and brings the repo's records current. Does not redefine the roles; reference/ holds their definitions.
```
本文の形(grok-ops の operator card と同じく、hot path が1枚目):

1. `# doc-ops`
2. 1段落。`# doc-ops` と `## Hot path` の間はこの3文**ちょうど**(`SKILLMD-OK` は「含む」ではなく一致で見る ── 含むだけの検査は、後ろに何を書き足しても通る):

   ```
   Read this right after a decision has been reached. It assigns that decision to a role and brings the repo's records current. The role definitions are in `reference/`, not here.
   ```
3. `## Hot path` ── 手順は `reference/doc-sync.md` が持つ規則の要約で、新しい規則を作らない:
   - Read the repo, do not assume: which directory holds the records, whether the decisions ledger is prose or unit form (a freeze pointer naming a unit path), whether knowledge/rulings are adopted (a startup mechanism naming them; file presence is not adoption).
   - Route each decision: why and what was chosen to decisions (unit form: `python3 scripts/new_decision.py unit`, one file per judgment, id from the clock); what is true now to STATUS, rewritten as a snapshot; what happens next to TODO, with completed lines the pass itself authored moved out to decisions; a durable fact that causes an accident when forgotten to knowledge; the owner's standing will to rulings. Adopting repos only for the last two.
   - Bring current: STATUS older than the latest decision gets rewritten. A completed item still in TODO Active that the pass itself authored moves out; an owner-authored one is surfaced, never deleted. Surface a reverse orphan (a decision with no TODO line and no enacting code) rather than fixing it.
   - Run the walker once: `python3 <this-skill>/reference/check_six_roles.py <repo>`. Surface every finding; never delete an owner-authored line. Exit 1 or 2 is a stop, not an UNKNOWN.
   - - Mark the run: the skill's PostToolUse hook runs `scripts/mark_ran.py` on this run's first successful tool call; nothing to type here. ── **この1行は Phase 4 が、hook を置くのと同じ commit で足す。Phase 1 では書かない。** 文面が「走らせろ」ではなく「hook が走らせる」なのは、`mark_ran.py` が hook payload の JSON を stdin から読む script で、session 識別子の無い stdin では exit 2 だから ── 人(や model)が shell から裸で打つと必ず失敗する。marker を落とすのは常に hook で、この行はその機構を hot path 上で可視にするためだけに在る。Phase 4 が足すのはこの1行ちょうど ── 同じ行に他の command や註を書き足さない(`HOOKS-DECLARED` と `HOTPATH-MARK` が strip 一致で当てるので、書き足せば赤)。Phase 1 の `SKILLMD-OK` は上の4手を**逐語で**だけ要求し(見出し語だけの検査では中身の無い card が通る)、`Mark the run` が既に在れば赤にする。足されたことは Phase 4 の `HOTPATH-MARK` が見る。
4. `## Read next`
   - `reference/doc-sync.md`: the full pass ── staleness signatures, the compliance verdict, the fix-vs-surface confidence gate. Open it when the hot path is not enough.
   - `reference/six-role-rules.md`: the rule table the walker enforces, three kinds per role.
   - `reference/scaffold.md`: only when the repo has no records yet.
   - `reference/doc-governance-detail.md`: the unit form's field list, id shape, relation types, and the must-read-minimum state layer. Open it when writing a record, not to recall that records exist.

**Acceptance**: `skills/doc-ops/` に SKILL.md と reference/ の6 file が在り、移した4 file の sha256 が Phase 0 と一致し、抽出2 file が元の節の逐語+見出し1行であり、SKILL.md の frontmatter が `name` と `description` の2 key ちょうどで `description` が下に逐語で固定した1行であり、本文が `# doc-ops` **ちょうどの行**で始まって(`# doc-ops extra` も、見出しの上に書かれた散文も赤)`## Hot path` と `## Read next` を持ち、`# doc-ops` と `## Hot path` の間が下に逐語で固定した1段落とちょうど等しく、file 全体に ASCII の外の**字母**を持つ行が1つも無く(Language policy ── CJK だけを弾くと accent 付きの仏語も Cyrillic も通る。`—` `…` のような約物は弾かない)、`registry.toml` が HEAD の全文をそのまま先頭に残したまま、`[skills.doc-ops]` の block が**ちょうど1つ**、下に逐語で固定した4行の姿で足されている(他 skill の entry を書き換えたら赤 ── out_of_scope が名指す grok-ops・herdr-ops の行もこの file に在り、Phase 5 の hash は skill directory しか見ない)。**その後ろに別 session の `[skills.*]` block が続いていることは赤にしない** ── この計画の走行中に他の作業が skill を登録することは止められず、増えた**名前**を judge するのは Phase 4 の `SKILLS-DELTA-DOC-OPS` の持ち分で(`observed.md` の道と `git log -S` の裏取りつき)、Phase 1 でそれを赤にすると、他 session の commit ひとつでこの Phase が二度と緑にならない。`[skills.*]` でないもの(宙ぶらりんの注釈、別種の table)が足されていたら赤、`skillctl.py validate doc-ops` と新しい hooks key の test と `tests.test_skillctl` 全体が通る。

**Validation**: 検査は1つの python process にまとめる。shell の `&&` 連鎖は最後の command の exit code しか残さないので、前段が落ちても最後の検査が通れば script 全体が exit 0 になり、「label が1つ足りない」ことを人間が数える羽目になる(Phase 0 と同じ形)。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase1.py
```
期待: exit 0 で、stdout が `BYTE-IDENTICAL-4 EXTRACTS-VERBATIM SKILLMD-OK REGISTRY-OK VALIDATE-OK HOOKS-TEST-HOOKS HOOKS-TEST-UNEXPECTED HOOKS-TEST-OTHER SKILLCTL-TESTS-OK SELFTEST-1-OK SELFTEST-2-OK` の11語ちょうど。1つでも落ちれば exit 1 で、stderr が `<label>: <理由>` の形で名指す。3件を suite 全体とは別に名指しで走らせるのは、test が存在しないときに `unittest` が「0件走って成功」ではなく `AttributeError` で非0を返すため ── 書き忘れがここで赤になる。さらに3件それぞれを、`skillctl.py` の当該箇所を**元に戻した写し**で1度ずつ走らせ、**赤になること**まで要求する ── 緑であることだけを見る検査は、中身の空な test も、何も assert しない test も緑にする。写しは `scripts/` と `tests/` を tmpdir に置いたもので、`tests/test_skillctl.py` が `Path(__file__).parents[1] / "scripts" / "skillctl.py"` を読む作りなので自足する(実測: 写しの中で既存の `test_allowed_frontmatter_keys_pass` が緑、`ALLOWED_FRONTMATTER_KEYS` から `"metadata",` の1行を落とすと赤)。戻し方は3件で違う ── 1件目は `"hooks",` を tuple から抜く、2件目は tuple に `"compatibility",` を足す(握りつぶしが広がった世界)、3件目は `if not _only_unexpected_allowed_keys(message):` を `if False:` にする(無条件に飲む世界)。3件目は外部 validator が在る機械でしか意味を持たないので、無い機械では mutant を要求せず stderr に1行残す(test 自身も同じ条件で skip される)。この顔ぶれと順番は検査 script の末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**Escalation**: なし ── この Phase の commit はまだ無いので、戻し方は `git checkout -- <Targets の追跡済み path>` と `rm -rf skills/doc-ops`(Commit 節の規則)。

**When it does not work**: description の長さで落ちることは無い ── 上で逐語に固定した description は 246字で、`skillctl.py` の上限 1024字の4分の1以下(数えた)。もし長さ以外の理由で `validate doc-ops` が description を弾いたら、詰めるのではなく**止めて owner に返す**(可視条件: `validate doc-ops` が非0で、その message が `description` を名指す)── description は Global Constraints の「逐語で固定した文言」の1つで、直すには計画側の `want` も同時に変えることになり、計画が自分を検証できなくなる。弾いた message をそのまま添えて返す。`git mv` が index の衝突で落ちたら、`git mv -f` ではなく一度 `git status` を読み、Phase 0 の CLEAN が崩れていないか確かめてから再実行する。両 self-test は置き場所に依存しない(両 script とも sibling を import せず、`__file__` からの相対 path も引かない ── `grep -n '__file__\|^from \|^import '` で確認済み。`check_six_roles.py --self-test` は `tempfile.TemporaryDirectory()` の下に `git init` で repo を建てるので外部 command の `git` は要るが、それは PATH から引くもので script の位置とは無関係)ので、移設で落ちる経路は無い。落ちたら Phase 0 の sha256 と突き合わせ、編集が混入していないか見る。`tomllib` が無い python(3.11 未満)なら、この Phase に来る前に `doc-ops-checks/phase0.py` の冒頭が exit 1 で止めている(そこに理由と現在の版が出る)── だからここでは何も差し替えず、`import tomllib` をそのまま読む。この検査だけを外部 command に置き換える道は取れない: 検査は1本の script で、末尾が `reg == WANT` で**登録された検査の顔ぶれ**を見るので、`REGISTRY-OK` を抜けば他が全部緑でも exit 1 になる。

---

### Phase 2: rika-chan から6役を外す

**Targets**:
- modify: `skills/rika-chan/SKILL.md`
- modify: `skills/rika-chan/reference/repo-shape.md`(89〜155行を削除、11行目と85行目から四役 governance の句を落とす)
- modify: `skills/rika-chan/reference/repo-docs.md`(5〜13行を削除、残る節を繰り上げ)
- modify: `skills/rika-chan/reference/supersession.md`(12行目・20行目の doc-sync / Four-role 参照)
- modify: `skills/rika-chan/reference/verification.md`(23行目の doc-sync 参照)
- modify: `skills/rika-chan/reference/detector_rules.py`(comment の doc-sync 参照。逐語は下の `FRAG` 表)
- modify: `skills/rika-chan/reference/detectors.md`(1行目 comment・5行目 prose の doc-sync 参照)
- modify: `skills/rika-chan/reference/detect.sh`(3行目 comment の doc-sync 参照)
- modify: `skills/rika-chan/reference/fleet_survey.py`(docstring の four roles。逐語は下の `FRAG` 表)
- modify: `skills/rika-chan/reference/shape_gate.py`(docstring 2箇所のみ、code は触らない。逐語は下の `FRAG` 表)
- create/modify: `_dev/plan/doc-ops-skill.observed.md`(Global Constraints の1番の道を通ったときだけ書く)
- test: `python3 scripts/skillctl.py validate rika-chan`、`python3 -m unittest discover -s tests`

**Interfaces**:
  - Consumes: Phase 1 が `skills/doc-ops/reference/` に置いた `six-role-rules.md` と `scaffold.md`(この Phase が消す節の行き先が既に在ること)。Phase 0 の基線 file から `reposhapebody <hex>` の1行(2 field、第2 field が hex)。
  - Produces: `skills/rika-chan/` の生きた面に6役の語が無い状態。除外は Global Constraints が数え上げた3つだけ ── `skills/rika-chan/_dev/`、Phase 4 が足す frontmatter の hook 行、そして `skills/rika-chan/reference/repo-rulings.md` の owner 裁定1行(下の Validation が逐語で allow し、その行が消えていたら stale として赤にし、許した行が HEAD の行と逐語で一致しなければ赤にする)。裁定行がもう1行出てきた場合に限り、`_dev/plan/doc-ops-skill.observed.md` の `phase 2: owner ruling kept at ... :: <逐語>` 行が4つ目の除外を足せる ── 足せる file は `repo-rulings.md` だけで、その文言も HEAD の行と照合される。この状態はこの Phase 自身の Validation が判定する。回復手順を踏んだ場合にだけ `_dev/plan/doc-ops-skill.observed.md`(`phase 2: ...` 行。踏まなければ存在しない)。Phase 3・4 はこの状態に依存し、再検査はしない ── ただし **Phase 5 は `RIKA-CLEAN-FINAL` で同じ走査を回し直す**。この計画は走行中に別 session の commit を許しているので、「この Phase が立てた」ことは「終了時にもそうである」ことを含意しないためである(outcome の約束は終了時の状態についてのもの)。Phase 4 が足す `doc_ops_gate.py` と hooks block はどちらも禁止語を持たないので、その再走査でも緑のままになる。

`skills/rika-chan/SKILL.md` の変更、anchor は行番号ではなく文字列(行番号は編集で動く):

- `0.1. Six-role detection:` で始まる行 ── 行ごと削除。
- `2. doc-sync パス(reference/doc-sync.md):` で始まる行 ── 行ごと削除し、以降の番号を繰り上げる(3→2、4→3、5→4、6→5、7→6、8→7、9→8)。
- `repo-docs パス(reference/repo-docs.md): 四役 doc・README/orientation map を整備する。` ── 番号を繰り上げたうえで `四役 doc・` を落とし、`repo-docs パス(reference/repo-docs.md): README/orientation map を整備する。` にする。
- `Six-role detection already ran: a blocked 0.5 still returns those lines. Six-role exit 1 or 2 is BLOCKED for the whole run and does not name DONE.` ── この2文を削除。段落の前半(blind-sweep の記述)は残す。
- `Six-role detection is the exception: exit 1 or 2 is BLOCKED for the whole run.` ── この1文を削除。前半 `UNKNOWN は走行を止めない。残りのパスは続け、件数を DONE 行に出す。` は残す。
- 返り書式の block から4行を削除: `- doc-sync(四役+plan):` の行、`- 準拠判定(global CLAUDE.md):` の行、`- 6役検知: RAN ──` の行、`- 6役検知 例:` の行。
- `- repo-shape: ... (走ったら repo-docs 内包済み)` は残す(repo-docs パス自体は残るため)。
- `Fill \`6役検知:\` from the kept JSON.` で始まる段落 ── 段落ごと削除。
- step 0 の `中心=掃除3パスと doc-sync が読む対象` ── `中心=掃除3パスが読む対象` にする。
- step 0 の `(後発 doc-sync が先発の台帳を上書きして項目を落とす)` ── `(後発の走行が先発の記録を上書きして項目を落とす)` にする。
- step 0 の `検索半径=参照追従の grep と四役台帳の照合が見る範囲` ── `検索半径=参照追従の grep が見る範囲` にする(18行目の同じ文に2つ目の語が在る。この1つを落とすと、この Phase 自身の `RIKA-CLEAN` が赤になる)。
- step 0 の `README と四役 doc・build/依存` ── `README・build/依存` にする。

`skills/rika-chan/reference/repo-shape.md`: 89行目 `## Six-role detection` から file 末尾(155行)までを削除。88行目までの編集は次の**2箇所だけ**。11行目の `The four-role governance docs, README orientation, and secret discipline (.gitignore / .env.example) belong to repo-docs: compose it, never duplicate it.` を `The README orientation and secret discipline (.gitignore / .env.example) belong to repo-docs: compose it, never duplicate it.` にする。そして85行目の `- repo-docs: owns four-role governance, README/orientation content, and secret discipline. repo-shape owns the tree-shape schema and calls repo-docs for that content. Do not duplicate either single source.` の**先頭の1句だけ**を `- repo-docs: owns README/orientation content and secret discipline.` に替える(同じ行の後半2文 `repo-shape owns the tree-shape schema and calls repo-docs for that content. Do not duplicate either single source.` はそのまま残す)。この2箇所以外は1 byte も変えない ── この「正解の姿」は Phase 0 が `reposhapebody` として sha256 で固定済みで、下の Validation がそれと照合する。104行目にあった `harness/global/reference/doc-governance-detail.md` への参照はこの削除で一緒に消える。

`skills/rika-chan/reference/repo-docs.md`: 5行目 `## 1. Working-doc governance:` から 13行目までを削除。3行目の `Two responsibilities, both method-not-boilerplate: (1) maintain working-doc governance, (2) maintain orientation and secret discipline.` を `One responsibility, method-not-boilerplate: maintain orientation and secret discipline.` にする。14行目 `## 2. Orientation map + .gitignore` を `## Orientation map + .gitignore` にする。冒頭の HTML comment `<!-- repo-docs パス ── repo の四役 doc・orientation・secret discipline の著述/整備。... -->` の `repo の四役 doc・` を落とす。`## How to do it` の中の `README and governance docs` は残す(repo を読む対象の記述であって、四役の定義ではない)。`5. Placement drift:` は残す。

移った pass を名指している残り5 file は、名前だけ直す(規則も挙動も変えない ── Global Constraints の「動作するコードは変えない」に収まる comment / prose の書き換え):

- `supersession.md:12` `Four-role ledger currency (STATUS/TODO/decisions staleness) is the doc-sync pass, run just before this one; do not re-author ledgers here.` ── `Ledger currency is the doc-ops skill's pass, not this one; do not re-author ledgers here.` にする。同じ文の後半 `two masks from doc-sync still hold here:` は `two masks from that pass still hold here:` にする。
- `supersession.md:20` `Four-role ledgers (STATUS/TODO) stay doc-sync's.` ── `Ledgers stay the doc-ops skill's.` にする。
- `verification.md:23` `The writing that invites the wrong resolution is a real finding for doc-sync; the absence is not.` ── `The writing that invites the wrong resolution is a real finding; the absence is not.` にする。
- `detector_rules.py:54` comment `# deliberate audit (\`detect.sh\`, a doc-sync pass) still runs it.` ── `# deliberate audit (\`detect.sh\`, a records pass) still runs it.` にする。code は1行も触らない。
- `detectors.md:1` HTML comment の `doc-sync の準拠判定と skill-shape の ship gate が両方ここを参照する` ── `記録パスの判定と skill-shape の ship gate が両方ここを参照する` にする。`detectors.md:5` の `doc-sync's compliance verdict and skill-shape's ship gate both apply this list` ── `The records pass's compliance verdict and skill-shape's ship gate both apply this list` にする。検出表の行は1行も触らない。
- `detect.sh:3` comment の `doc-sync の準拠判定 / skill-shape の ship gate が` ── `記録パスの判定 / skill-shape の ship gate が` にする。shell の実行行は1行も触らない。
- `detectors.md:13` の表の行 `| bold-emphasis | existence | ... | instruction docs + four-role docs + commit messages | ... |` ── 適用対象の欄の `four-role docs` を `governance docs` にする。検出器の列(`grep` の式・判定・処置)は1字も触らない。
- `fleet_survey.py:136` docstring `"""The one directory holding the four roles, whose name is the repo's own."""` ── `"""The one directory holding the governance records, whose name is the repo's own."""` にする。code は1行も触らない。
- `shape_gate.py:185` docstring の `ordinary orientation docs, the four-role ledgers, and` ── `ordinary orientation docs, the governance ledgers, and` にする。docstring の中の語1つで、`check_skill` の挙動には掛からない(`shape_guard.py` が import するのはこの module の関数であって docstring ではない)。code は1行も触らない。

- `shape_gate.py:281-288` ── `check_repo` の docstring。現物(`shape_gate.py:282-288`、実測):

```
    """Link resolution and secret discipline.

    The six governance roles (TODO / STATUS / decisions / archive / knowledge /
    rulings) belong to check_six_roles.py. Restating one of their rules here
    would put the same rule in two places, which is the drift this pass exists
    to catch.
    """
```

  を、禁止の**理由**を保ったまま移った行き先を指す形に書き換える:

```
    """Link resolution and secret discipline.

    The governance-record rules belong to the doc-ops skill. Restating one of
    them here would put the same rule in two places, which is the drift this
    pass exists to catch.
    """
```

  これで6役の列挙と `check_six_roles` の語が消え、「ここに規則を restate するな」という禁止は残る。
  docstring だけで、`check_repo` の body(`del since` 以降3行)は1行も触らない。

次の1行は、この Phase では**触らない** ── 下の Validation がこの行を逐語で除外する。理由は Validation の直後「この検査が見ているもの、見ていないもの」に書く。

- `repo-rulings.md:17` ── owner の裁定行。逐語: ``Renaming the four-role directories to `docs/` is explicitly refused by this repository. Do not propose it.``

**Acceptance**: rika-chan の生きた面に6役の語が1つも無く(`_dev/` と、名指し除外の `repo-rulings.md:17` の1行を除く。その除外行は HEAD の行と1字違わないこと ── 許した句だけを残して行の後半を消す書き換えは赤)。owner 裁定の行がもう1行出てきた場合に限り、上の Produces が書いた道で**4つ目の除外が1件だけ**足せる ── `_dev/plan/doc-ops-skill.observed.md` の `phase 2: owner ruling kept at skills/rika-chan/reference/repo-rulings.md :: <逐語>` 行で、その文言が HEAD のその file の行と逐語で一致することまで検査する。**足せるのは1件まで**で、2件以上は計画が数えていない状況なので止めて owner に返す(`RIKA-CLEAN` がそう判定する)。足せる file も `repo-rulings.md` だけ、`repo-shape.md` が Phase 0 の `reposhapebody` と 1 byte 違わず、SKILL.md の走行 step が `0.`・`0.5.`・`1.`〜`8.` の連番になっており、触る3つの `.py`(`detector_rules.py`・`fleet_survey.py`・`shape_gate.py`)が docstring を落とした AST で HEAD と一致し(変わったのが comment と docstring だけであること)、**かつ** その3 file も HEAD にこの計画が逐語で名指した置換だけを当てた姿と byte 単位で一致し(その逐語は上の手順が書いたものと同一 ── `shape_gate.py` の `check_repo` docstring は段落ごと替わり、6役の列挙が残らない)(AST の側は comment と docstring を落としてから比べるので、この Phase が実際に書き換える面はそこでは見えていない)、散文 file が HEAD にこの計画が逐語で名指した編集だけを当てた姿になっており(`supersession.md`・`verification.md`・`detectors.md`・`detect.sh` は byte 単位、`repo-docs.md` は節を1つ落としたうえで byte 単位、`SKILL.md` は「今在る行が HEAD の行・名指した置換・番号を1つ繰り上げた step 行のどれかから導ける」かつ「消えた行はどれも6役の語を持つ」かつ「HEAD で1度しか現れない行が、今も1度だけ、HEAD と同じ順に現れる」── 最後の1つが無いと、集合で見る前の2つは段落の入れ替えも行の複製も通してしまう)、`skillctl.py validate rika-chan` と repo の test が通る。

**Validation**: Phase 0・1 と同じく、1つの python process にまとめて label を集める。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase2.py
```
期待: exit 0 で、stdout が `RIKA-CLEAN REPOSHAPE-EXACT STEPS-RENUMBERED CODE-UNCHANGED NO-COLLATERAL VALIDATE-OK TESTS-OK` の7語ちょうど。`CODE-UNCHANGED` は3つの `.py` を HEAD の姿と比べる ── docstring を落とした AST が一致することを見るので、comment の書き換えは通り、code の書き換えは(test が通っても)赤になる。`TESTS-OK` は `shape_gate.py` と `fleet_survey.py` に手が入るために足してある ── docstring しか触らないという主張を、この repo のテストで裏を取る。`RIKA-CLEAN` が落ちれば、stderr が残った行を `path:行番号: 本文` で全部名指す。`skills/rika-chan/_dev/` は凍結された自前の台帳なので走査から外す(append-only、書き換えない ── Global Constraints の例外(2))。この顔ぶれと順番は検査 script の末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**この検査が見ているもの、見ていないもの。** pattern が拾うのは**6役 pass の語彙**(`6役` `四役` `six-role` `four-role` `doc-sync` `準拠判定` `check_six_roles` `list_six_role_targets`)で、役の名前そのもの(`TODO` `STATUS` `decisions` `archive` `knowledge` `rulings`)は拾わない。これは意図した境界で、frame がそう定めている:

- constraint「reposhape は tree の形の仕事として rikachan に残る」── `repo-shape.md:41` の `exactly one governance dir holding \`STATUS.md\` / \`TODO.md\` / \`decisions/\` / \`archive/\`` は tree 形の schema そのもので、残る側。`shape_gate.py:177` の `OWNED_NAMES = frozenset({"README.md", "SKILL.md", "STATUS.md", "TODO.md"})` と `fleet_survey.py:147-148` の存在検知も同じ(file 名として役名を使っている)。
- out_of_scope「6役の中身の作り直しもしない ── 置き場所を動かすだけ」── `supersession.md:15` の `A decisions entry is never a deletion target: the ledger is append-only`、`skill-shape.md:27` の `it lives in decisions/architecture, never in a runtime doc`、rika-chan 自身の8番 step が owner 裁定を `reference/repo-rulings.md` へ流す規則は、どれも rika-chan 自身の仕事の規則で、6役 governance の定義ではない。

Phase 1 と Phase 2 を当てたあとに rika-chan の生きた面へ残る役名の言及は**実測で46行**(Phase 1 が `doc-sync.md` / `check_six_roles.py` / `list_six_role_targets.py` を持ち出したあとの数)、その全部が上の2類のどちらか ── file 名・directory 名としての用法か、rika-chan 自身の台帳規則。役名まで禁止語にすると reposhape の schema と rika-chan 自身の記録規則が壊れ、frame の constraint と out_of_scope の両方に反する。

`repo-rulings.md:17` を除外するのも同じ境界の帰結であって、その行だけの特例ではない ── 同じ file の `:23`(TODO/STATUS の bold は owner の prose)、`:39`(TODO の rationale 規則と global の食い違い)、`:41`(P1 in the TODO)も owner の裁定で、いずれも役名を**名前として**使っている。`:17` だけが禁止語(`four-role`)を含むのは、その裁定が「四役 directory」という**名前**について述べているからで、rika-chan が6役 governance を実行しているからではない。owner が自分の言葉で書いた standing will なので、文言は変えない。Phase 5 の decisions unit に「owner 裁定として残した」と1行書いて surface する。

**Escalation**: なし。

**When it does not work**: `RIKA-CLEAN` の stderr が上の Targets に無い file を出したら、その file が6役の記述を持つ別の面(`runtime.md`、`blind-sweep.md` 等)。同じ規則で**削る**(この Phase は rika-chan 側しか Targets に持たないので、doc-ops へ書き足すのはここではできない): pass 固有の手順なら文言を6役に依存しない形へ、定義なら、その定義が Phase 1 の持ち出し先に既に在ることを確かめてから消す ── 可視条件は `grep -rF '<その定義の実質の1文>' skills/doc-ops/reference/` が1件以上。0件なら Phase 1 の棚卸しが漏れていたということで、これは計画の穴なので止めて owner に返す(Targets を走行中に doc-ops 側へ広げない)。計画の Targets 節は書き換えない: Global Constraints の1番の道を通り、`_dev/plan/doc-ops-skill.observed.md` に `phase 2: added <path> (found by RIKA-CLEAN)` を1行書いて、その path と `observed.md` を同じ commit に入れる。その file の中で**行を書き換えた**なら、書き換え1行につき `phase 2: <path> :: <HEAD の行の逐語> :: <今の行の逐語>` も1行ずつ書く ── `NO-COLLATERAL` はこの対に載っている置換しか許さない(行を足すのは許さない。削るだけなら対は要らない)。hit が `skills/rika-chan/reference/repo-rulings.md` の owner 裁定なら削らない。計画の `allow` 表は走行中に書き換えられないので、`_dev/plan/doc-ops-skill.observed.md` に `phase 2: owner ruling kept at skills/rika-chan/reference/repo-rulings.md :: <その行の逐語>` を1行書く ── `RIKA-CLEAN` はこの形の行だけを4つ目以降の除外として読み、しかもその文言が HEAD のその file の行に逐語で在ることを確かめるので、任意の行を許す抜け道にはならない。書いたら `observed.md` をその commit に入れ、Phase 5 の decisions unit にも「owner 裁定として残した」と書いて surface する(owner の行は消さない)。`REPOSHAPE-EXACT` が落ちたら、11行目か85行目の置換が Phase 0 の置換と1字違う ── `git diff skills/rika-chan/reference/repo-shape.md` を読んで、85行目の後半2文を巻き込んで消していないか、11行目の `(.gitignore / .env.example) belong to repo-docs:` 以降を残しているか確かめる。Phase 0 の `doc-ops-checks/baseline.sh` は両方の置換を `assert body.count(a) == 1` で1箇所ずつ当てているので、基線側が黙って外れることは無い。

---

### Phase 3: global CLAUDE.md を引き金1行にする

**Targets**:
- modify: `harness/global/CLAUDE.md`
- modify: `harness/generated/AGENTS.md`(`scripts/render_harness.py` が書く)
- test: `python3 scripts/render_harness.py --check`、`python3 -m unittest tests.test_context_budget`

**Interfaces**:
  - Consumes: Phase 1 が `skills/doc-ops/reference/doc-governance-detail.md` を作っていること(global から消える pointer の行き先)。Phase 0 の基線 file から `bytes harness/global/CLAUDE.md <n>` の1行(3 field、第3 field が数)と、`langpolicy <hex>`・`globalhead <hex>` の2行(いずれも2 field、第2 field が hex)。
  - Produces: `harness/global/CLAUDE.md` が Language policy 節と Documentation governance 節の引き金1行だけになった状態。`harness/generated/AGENTS.md` がそれを埋め込んだ再 render 済みの状態。Phase 5 の done_criteria 観測がこれを読む。

`harness/global/CLAUDE.md` の `## Documentation governance` 節の本文2 bullet(`- Four roles: TODO = ...` と `- Must-read-minimum state layer ...`)を削除し、次の1行に置き換える:

```markdown
- When a decision has been reached, read the doc-ops skill and record it there. It holds the roles, the ledger forms, and the state layer.
```

`## Language policy` 節は1 byte も変えない(下の Validation が Phase 0 の `langpolicy` sha256 と照合する)。節の順序も変えない。file はこの2節だけになる。

続けて `python3 scripts/render_harness.py` を走らせ、`harness/generated/AGENTS.md` を再生成する。

**Acceptance**: `harness/global/CLAUDE.md` が **`## Language policy` より上の頭 + Language policy 節 + `## Documentation governance` + 空行 + 引き金1行**とちょうど等しい ── 節を数えるのではなく file 全体が一致することを見るので、節の中に散文が残っていても別の見出し階層が足されていても赤になる。頭と Language policy 節は基線と 1 byte 違わず、6役の名前を1つも含まず、`render_harness.py --check` が通り、byte 数が Phase 0 の基線より小さい。

**Validation**: Phase 0〜2 と同じく1つの python process にまとめる。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase3.py
```
期待: exit 0 で、stdout が `TRIGGER-EXACT NO-ROLE-NAMES NO-RIKA-MENTION GLOBAL-SHAPE-OK RENDER-OK BUDGET-OK RENDER-TESTS-OK` の7語ちょうど。`TRIGGER-EXACT` を先に置くのは、`NO-ROLE-NAMES` が「引き金1行を除いてから数える」ので、その1行が逐語であることを先に確かめておく必要があるため。この顔ぶれと順番は検査 script の末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**Escalation**: なし。

**When it does not work**: `render_harness.py --check` が差分を出したら、`--check` なしで1回走らせてから再度 `--check`。それでも差分が残るなら、`harness/generated/AGENTS.md` を手で編集していないか `git diff` で確かめる(この file は生成物で、手編集は render-guard hook が surface する)。`tests/test_write_guards.py:92` は `harness/global/CLAUDE.md` の**存在**を主張する(`self.assertTrue(target.is_file(), ...)`)── path を動かさない限り緑のまま。中身を読む test は在る ── `tests/test_render_harness.py:76-81` の `test_global_contains_only_exact_claude_guidance` が `render_harness.CLAUDE_GLOBAL.read_text().strip()` を `render_global()` の出力に `assertIn` する。だからこの Phase は編集後に必ず再 render する必要があり、上の Validation はこの test module を名指しで走らせている(`RENDER-TESTS-OK`)。`tests/test_harnessctl.py:53` にも同じ path が出るが、そちらは仮 repo を組み立てる fixture の dict の key で、実 file への検査ではない。`tests/test_context_budget.py` は上限だけを見る(`assertLessEqual`、下限は無い)ので、縮めて落ちることは無い。

---

### Phase 4: 両面に doc-ops 先行の gate を足す

**Targets**:
- create: `skills/doc-ops/scripts/mark_ran.py`(`scripts/` directory はこの file と一緒にここで生まれる ── git は空 directory を持てないので Phase 1 では作れない)
- create: `skills/rika-chan/reference/doc_ops_gate.py`(拒否時に `~/.local/state/agent-harness/doc-ops/refusals.log` へ1行追記する)
- modify: `skills/doc-ops/SKILL.md`(frontmatter に `hooks:`、hot path の最後に mark の1行)
- modify: `skills/rika-chan/SKILL.md`(frontmatter に `hooks:` ── claude 面だけに効く)
- modify: `harness/config/hooks.toml`(`[[hooks]]` を1つ足す ── id `doc-ops-gate`、`script = "skills/rika-chan/reference/doc_ops_gate.py"`、`claude_events = []`、`codex_events = ["UserPromptSubmit"]`。既存12件の宣言は1 byte も触らない)
  ── `script` は省けない。`render_harness.py:198-199` が `script` と `external_script` の**ちょうど一方**を要求し(`hook {id} needs exactly one of script, external_script`)、`:201-203` が repo 相対で解決して実在を確かめる(`hook script missing: {path}`)。置き場は `harness/hooks/` に縛られない ── 既存12件はそこに在るが、render は repo 相対の実在する path なら何でも受ける(`:201` の `context.repo / spec["script"]`)。両面が同じ1本を走らせることが、この計画の「判定 script は1本」の意味である。
- modify: `tests/test_render_harness.py`(`:114-142` が codex 面の hook を SessionStart の1本ちょうどと assert している ── codex に行を1つ足す以上、ここを直さなければ Phase 0 とPhase 5 の `scripts/check.py` が必ず落ちる。直すのは**数と顔ぶれ**だけで、assert の形は変えない)
  ── `harness/config/surfaces.toml` は**触らない**。`[surfaces.codex]` の `events` は既に `["SessionStart", "UserPromptSubmit", "Stop", "SubagentStart", "SubagentStop"]` で `UserPromptSubmit` を宣言済みなので(`harness/config/surfaces.toml:27`)、`render_harness.py:249` の `surface {surface} does not support hook event {event!r}` は起きない。この計画が `surfaces.toml` に触れば、触った理由を説明できない差分が残る。
- install(repo の外): `~/.codex/hooks.json` を新しい render へ張り替える ── **`python3 scripts/harnessctl.py --machine mac-main install --replace`**。`hooks.toml` に書いて `render_harness.py --check` が緑になっても、codex はまだ古い render を読んでいる ── `~/.codex/hooks.json` は `harnessctl.py:270-271` が install のたびに作る `~/.local/state/agent-harness/rendered/<machine>/<stamp>/codex-hooks.json` への symlink で、`--check` はそれを張り替えない(seats round 55、coldread・assumption 席)。**`--machine mac-main` を省かない** ── 裸の `install` は `--device <hostname>`(この機械では `ivymeenoMacBook-Air.local`)で render するが、既存の symlink 群が指しているのは `rendered/mac-main/` で、省くと device identity が分岐して衝突する(`docs/decisions/2026-07-19-harvest-family.md`。そこでの正解も `--replace` ではなく machine 名を付けることだった)。**`--replace` も省けない** ── `codex/hooks` の `_surface_status` は symlink の target ではなく**中身**で判定する label で(`harnessctl.py:331-339`。render は毎回新しい version directory を作るので target は必ず変わる)、この計画は中身を変えるのだから、宣言を足した時点で必ず `drift` になる。`install_surfaces` は `ok-link` でない dest が実在すれば `replace` 無しで `collision: <dest>; rerun with --replace` を上げ、その判定は `dry_run` の分岐より**手前**に在る(`harnessctl.py:461-467`)── つまり `--dry-run` による preview も走らない。transaction id は install が出すので控える。戻し方は `python3 scripts/harnessctl.py rollback <transaction_id>` ── この id は skill 側と surface 側の2つを束ねた **group id** なので、1回の rollback で両方が戻る(`harnessctl.py:777-788`)。**この install は harness 面だけの操作ではない** ── `HarnessManager.install()` は先に `self.skills.install()` を**名前なしで**呼ぶので、登録済みの全 skill が対象に入り(`harnessctl.py:683-688`。`selected()` は要求が空なら全 skill)、そのあとで surface・settings/MCP・global git hook を張る(seats round 56、coldread・attacker 席が同じ偽を指した)。**触る先は `--dry-run` ではなく `audit` で読む** ── 上のとおり `--dry-run` はこの場面では1行も出さずに落ちる。代わりに **`python3 scripts/harnessctl.py --machine mac-main audit`** を走らせる。skill も surface も1行ずつ `target=` `name=` `status=` で出て、skill 側も `status=ok-link` の語を実際に使う ── `install --dry-run` が skill について出す `OK <target>/<skill> already linked` / `LINK` / `COPY` は別の語彙なので、そちらを可視条件にしてはいけない。**`audit` は読むだけではない** ── `HarnessManager` は構築時に `~/.local/state/agent-harness/rendered/<machine>/<stamp>/` を作ってそこへ render する(`harnessctl.py:220-233`)ので、走らせるたびに state に1 directory 残り、その下が書けない環境では audit 自身が `PermissionError` で落ちる。repo は書き換えない。

**止まる条件**: `GOOD_STATUSES`(`harnessctl.py:33` = `ok-link` / `ok-copy` / `ok-merge` / `not-managed`)の外に出た行のうち、**次の3つ以外が1つでも在れば、止めて owner に返す** ── `--replace` はその行も一緒に書き直すので、この計画が触ると宣言していない面を巻き込む。

1. `target=surface name=codex/hooks status=drift` ── この Phase が起こした当の変化。
2. `target=claude name=doc-ops status=missing` と 3. `target=codex name=doc-ops status=missing` ── Phase 1 が `registry.toml` に doc-ops を**登録**する一方、runtime link を張るのは Phase 5 手順2なので、Phase 4 の時点では登録済みで未導入。`audit` はそれを各 target で `missing` と報告する(`skillctl.py:533-551`)。**予定どおりの姿なので、ここは止める理由にならない。**

**この install は doc-ops も一緒に導入する。** `HarnessManager.install()` は `self.skills.install()` を名前なしで呼ぶので、登録済みの全 skill が対象で、doc-ops もその中に在る ── つまり Phase 5 手順2の `skillctl.py install doc-ops` は、このとき既に張られた link を見て `OK claude/doc-ops already linked` を出して素通りする(`skillctl.py:376-379`)。**衝突にはならない**(`collision` は `lexists(dest)` かつ link 先が違うときだけ)。その回も **transaction id は必ず出る** ── `Manager.install()` は dest を調べる**前**に `_new_transaction("install")` を作り、最後に `committed` にして id を返す(`skillctl.py:361`・`:429-433`)。違うのは中身で、全部が already-linked ならその manifest の `actions` は**空**になる。**空の transaction を rollback しても doc-ops の link は戻らない** ── 張ったのはこの Phase の harnessctl install なので、戻す handle はこの Phase の **group id** のほうである。

**既知の drift が1つ在る。** 2026-09-24 の実測で `audit` は31行を返し、30行が良い status、`target=surface name=claude/settings-env status=drift` の1行だけが外に出ていた(doc-ops 登録前の計測なので、Phase 4 では上の2行が増える)。この計画とは無関係な既存の drift なので、上の条件により Phase 4 はここで止まり、owner が「先に直す」か「承知の上で `--replace` を通す」かを決める。**executor が自分で決めない。** ── **この1行は 2026-09-25 に owner が「先に直す」を選んで解消済み**(原因は `SEATS_DEFAULT_RUNTIME=codex` が `~/.claude/settings.json` に手置きされ、`harness/config/settings.toml` の `[env]` に宣言が無かったこと。宣言へ移した ── commit `61049653`)。だからこの行は走行時には出ないはずで、**出たら別の乱れ**なので上の条件どおり止める。戻し方は `python3 scripts/harnessctl.py rollback <transaction_id>` で、install が出す id は skill 側と surface 側の2つを束ねた **group id** なので、1回の rollback で両方が戻る(`harnessctl.py:777-788`)。`skillctl install` の transaction とは別系統で、id も別に出る。
- create/modify: `_dev/plan/doc-ops-skill.observed.md`(**下の回復手順を踏んだときだけ**。この Phase が最初に作ることがある ── Phase 5 の Targets にも在り、Phase 5 は追記する側。無ければ作り、在れば末尾に足す)
- test: `MECHANISM-OBSERVED`(下の Validation の中で、両 script に JSON を直接流し込む)、`python3 scripts/skillctl.py validate --all`
  ── 両 script に `--self-test` は**要求しない**。script が自分で名乗る自己検査は、script と同じ人が書くので `print("ok")` の stub でも緑になる(この Phase の Validation 冒頭がそう書いている)。`MECHANISM-OBSERVED` がその役を丸ごと引き取るので、ここで `--self-test` を**成果物として挙げると、誰も走らせない約束が Targets に残る**。

**Interfaces**:
  - Consumes: Phase 1 の `skills/doc-ops/SKILL.md` と、Phase 1 が `ALLOWED_FRONTMATTER_KEYS` に `hooks` を足した `scripts/skillctl.py`。Phase 2 の rika-chan SKILL.md。Phase 0 の `_dev/plan/doc-ops-skill.baseline.records.txt` から `skills/` で始まる行の集合。
  - Produces: **Claude Code の面で** `doc-ops` を通さずに rika-chan を起動すると、**最初の tool 呼び出し**が exit 2 で拒まれる状態。この Phase が書き換えるのは repo の中の正本 `skills/rika-chan/` だけなので、その状態が実際に配られているのは `~/.claude/skills/rika-chan` がこの正本への symlink である間だけ ── Phase 5 の `SYMLINK-OK` が doc-ops と rika-chan の両方についてそれを見る。**同じ順序を codex 面でも効かせる**が、そちらは同じ機構では載らない ── claude 面の仕組みは Claude Code の skill frontmatter hook で、この repo に先例が無く(`grep -l '^hooks:' skills/*/SKILL.md` が空)、`~/.agents/skills` は複数の runtime が**共有して読む**面で、この repo がそこについて書き留めているのは **OpenCode** が読み取り専用の消費者だということだけである(`docs/decisions/2026-07-19-opencode-hardening.md:8`「OpenCode is a read-only consumer of the existing `.agents/skills` surface, not a third canonical or runtime tree.」、`docs/STATUS.md:88`「OpenCode reads the existing `.agents/skills` tree without gaining a third install surface.」)── **この2行は OpenCode について述べたもので、codex runtime が skill frontmatter の hook をどう扱うかは述べていない。** 引くのは「その面を共有する消費者が他にも居る」ことまでで、codex の挙動の根拠にはならない。根拠が無いのは文字どおり**この repo に記述が無い**からで、外の文書も Claude 式の SKILL.md frontmatter hook に当たるものを codex について定めていない(OpenAI が文書にしているのは plugin 同梱の lifecycle hook ── `https://developers.openai.com/plugins/build/plugins` が 「When your plugin is enabled, the Codex runtime can load lifecycle hooks from your plugin alongside user, project, and managed hooks.」と定め、その発見先を 「Codex discovers `hooks/hooks.json` by default」と 書いている。`https://learn.chatgpt.com/docs/hooks` はさらに具体で、置き場を 「Codex discovers hooks next to active config layers in either of these forms: `hooks.json` [or] inline `[hooks]` tables inside `config.toml`」と定め、event 名には `PreToolUse`・`PostToolUse` が在る ── **event 名は同じでも、装填の単位が違う**。Codex 側は config 層(user 直下・repo の `.codex/`・profile・企業管理の `requirements.toml`)と plugin で、**skill の起動に紐づく宣言は無い**。層の数え上げは「採らなかった案」の側に置いた ── そこに per-agent TOML(`~/.codex/agents/*.toml`)という未実測の道も書いてある。どの層で受けるにせよ、装填の単位が skill の起動でないことは変わらない。同じ頁は 「Plugin-bundled hooks are non-managed hooks, so Codex skips them until the user reviews and trusts the current hook definition.」とも言う ── つまり **粒度は plugin、置き場は `hooks/hooks.json`、既定は不発火**で、skill 単位でも SKILL.md の frontmatter でもない。`https://developers.openai.com/plugins/guides/submit-claude-plugin` の 「Adapt command hooks for the Codex hook runtime」も同じ粒度を 指す。どちらの頁も、同じ面に置いた SKILL.md の frontmatter が読まれるとは書いていない)。**この機械で実測した**(2026-09-24、`codex-cli 0.156.1`): codex は現に hook を走らせており、その宣言は `~/.codex/hooks.json` に在って、形は Claude Code と**同じ入れ子**(`hooks: { <Event>: [ { hooks: [ {type, command, timeout} ] } ] }`)。信頼も同じ形で要り、`~/.codex/config.toml` の `[hooks.state."<hooks.json の path>:<event>:<i>:<j>"]` に entry が立って初めて走る(`codex --dangerously-bypass-hook-trust` という逃げ道が在ることが、既定では走らないことの裏)。つまり **codex に足りないのは hook ではなく、skill の起動に紐づけて装填する道**である。だからこの計画は「codex に hook が無い」とは言わない ── 言えるのはこうである: **`skills/rika-chan/SKILL.md` の frontmatter に書いた hook は codex 面では装填されない**(codex が hook を探すのは config 層と plugin で、`~/.agents/skills/*/SKILL.md` ではない)。同じ gate script は codex 面でも**そのまま動く** ── 止めているのは script の互換性ではなく、装填の粒度だけ。両面が**同じ正本の symlink** である以上 file は1つで、違うのは runtime が hook を読むかどうかだけ ── 配られる file が両面で同じことは `SYMLINK-OK` が見る。**だから codex 面の gate は別の層に置く** ── `harness/config/hooks.toml` の `[[hooks]]` 1件を `scripts/render_harness.py` が `codex-hooks.json` へ render し、それが `~/.codex/hooks.json` として配られる。判定 script は同じ `doc_ops_gate.py` の1本で、両面が同じ file を走らせる。

**ただし受ける event は両面で違う。claude 面は `PreToolUse`、codex 面は `UserPromptSubmit` である。** これは好みではなく、codex で skill が読み込まれる時点が違うことによる。**実測 2026-09-24、codex-cli 0.156.1**: prompt に `$rika-chan` と書いて `codex exec` を走らせると、rollout には owner が打った文字列の直後に、codex 自身が足した input がもう1つ載る ──

```json
{"type":"input_text","text":"$rika-chan Report only the first concrete step its SKILL.md tells you to take."}
{"type":"input_text","text":"<skill>\n<name>rika-chan</name>\n<path>~/harness/agent-harness/skills/rika-chan/SKILL.md</path>\n---\nname: rika-chan\n…"}
```

(上の `<path>` は実物では home の絶対 path で、leak-check を通すため `~` に直してある ── それ以外は逐語。)

**SKILL.md の本文は model が走る前に prompt へ展開される。** つまり codex 面では「skill を読むための tool 呼び出し」が存在せず、`PreToolUse` に置いた gate は**一度も発火しない** ── 最初の tool 呼び出しが起きる時にはもう skill は読み込まれている。binary 側の裏も取れている: `$` 付きの言及は `collect_explicit_skill_mentions`(`ext/skills/src/selection.rs`)が拾い、`UserInput::Skill { name }` という構造化された input variant になり、placeholder の綴りは `[skill:$`(いずれも `codex-cli 0.156.1` の binary 内の文字列)。

`UserPromptSubmit` なら間に合う。codex の binary に埋まっている JSON schema `user-prompt-submit.command.input` は必須 field を `cwd`・`hook_event_name`・`model`・`permission_mode`・**`prompt`**・`session_id`・`transcript_path`・`turn_id` と定め(`turn_id` の註は「Codex extension: expose the active turn id to internal turn-scoped hooks.」)、対になる `user-prompt-submit.command.output` は `"decision": {"enum": ["block"]}` と `reason` を持つ。owner が打った prompt 本文が stdin に載り、拒める。

**装填が config 層なので、この hook は codex の全 session の全 prompt で走る。** それでも拒むのは rika-chan を名指した prompt だけで、out_of_scope の「対象の agent は rikachan だけ」はそこで保たれる ── 判定は `prompt` が文字列 `rika-chan` を含むかどうか。**この1本が両方の入口を覆う**: `$rika-chan` という明示 mention も、「rika-chan の skill を使って」という自然文の依頼も、どちらも同じ綴りを含む。見ているのが model の shell 呼び出しではなく **owner が打った prompt そのもの**なので、path が token に割れる書き方(`cd ~/.agents/skills/rika-chan && cat SKILL.md`)は問題にならない ── それは model の手であって入口ではない。

**覆わないものは1つだけで、計画はそれを明記する**: 名前を出さずに依頼したとき(例「repo の整備を一通りやって」)。この場合 codex は skill を catalogue から自分で選ぶので、prompt に `rika-chan` の綴りが無く、gate は素通りする。塞ぐには全 prompt を拒むしかなく、それは out_of_scope に触れる ── だから塞がない。

**codex 面が `tool_name` を持たないことの帰結**: `UserPromptSubmit` の schema に `tool_name` は無い。そこで拒否 log の行は `event=` を1つ増やし、`<YYYY-MM-DDThh:mm:ssZ> session=<id> event=<hook_event_name> tool=<name または -> seq=<n>` とする ── `hook_event_name` は両面の schema で必須なので、これは両面が必ず持つ field である。claude 面は `event=PreToolUse tool=Bash`、codex 面は `event=UserPromptSubmit tool=-` になる。Phase 5 の観測2は、面ごとに `event=` がその面の event 名であることと `seq=1` を見る(`tool=` は claude 面だけの判定材料)。

**`doc_ops_gate.py` は `hook_event_name` で分岐する1本**である。分けるのは「どこを見るか」だけではない ── **綴りで絞るかどうか**が面で違う。

`PreToolUse`(claude 面)では**綴りを見ない**。この hook は rika-chan 自身の SKILL.md frontmatter に在り、Claude Code の文書どおり **rika-chan を起動した session にしか登録されない**(上で引いた「Claude Code registers them when you or Claude invoke the skill」)── つまり hook が存在すること自体が既に「rika-chan が走っている」を意味していて、out_of_scope の「対象の agent は rikachan だけ」は**装填の仕組みが**守っている。ここで綴りを見てはいけない: 最初の一手が `rika-chan` の綴りを含まない普通の command (`git status` など)だと gate は exit 0 を返し、それは `once` の言う **successful run** なので hook がそこで外れ、gate は二度と走らない。done_criteria 例2 は満たされない。(seats round 54 で coldread・assumption・attacker・citation・outside の5席が、runtime をまたいで同じ所を突いた。)

`UserPromptSubmit`(codex 面)では**綴りで絞る**。こちらは config 層装填で codex の全 session の全 prompt に掛かるので、絞らなければ codex 全体を止める gate になり、out_of_scope を破る。そして**この1本が marker も書く** ── codex は SKILL.md frontmatter の hook を読まないので、doc-ops 側の `PostToolUse` marker hook は codex 面には載らない。codex が doc-ops を見られる event は `UserPromptSubmit` だけである(`harness/config/surfaces.toml:27` の `[surfaces.codex].events` に `PostToolUse` は無い)。だから同じ hook が、prompt に `doc-ops` の綴りが在れば marker を置き、`rika-chan` の綴りが在れば marker を見る。順は**先に置いて、あとで見る** ── 1つの prompt が両方を名指したとき(`$doc-ops のあと $rika-chan`)は通す。owner が順序どおりに頼んでいるからである。

**その帰結として、marker の意味は面で違う。これを計画はここで明記する**(owner 裁定 2026-09-24、「非対称を受け入れる」)── claude 面の marker は「doc-ops の走行中に tool 呼び出しが1つ成功した」を証明する(`PostToolUse` は成功した呼び出しにしか発火しない)。codex 面の marker が証明するのは「**その prompt に `doc-ops` の綴りが在った**」までで、owner がそれを頼んだことも、doc-ops が実際に何かをしたことも証明しない。綴りしか見ないので、`doc-ops は使わず $rika-chan だけで行く` のような**否定的な言及でも marker は立ち、その prompt はそのまま通る**(seats round 55、citation 席)。だから done_criteria 例2 が codex 面で立てる主張は claude 面より弱く、`$doc-ops` と打つだけで gate は通る。**この反例を塞ぐ probe は置かない** ── 否定を綴りから読み分ける判定は自然言語の解釈であって、この計画が置いている機械判定ではない(「`doc-ops` を使わない」と「`doc-ops` を使わない**わけではない**」を正しく分ける regexp は無い)。これは綴り判定の限界と同じ種類の限界で、同じ理由で受け入れる ── codex の rollout には skill が起動したという構造化された記録が無く(実測 2026-09-24)、prompt の綴り以外に見るものが無い。強くする道は codex plugin (装填の粒度が skill になり、marker が走行の証拠に戻る)だが、それは repo に成果物を1つ増やし配り方まで決めることになるので「採らなかった案」に置いてある ── 可視条件もそこに書いた。

どちらの面でも marker(下の (a))が在れば exit 0、無ければ拒む。**拒み方が両面で同じかは未実測** ── claude 面と codex 面の `PreToolUse` が exit 2 + stderr で塞ぐことは測れている(codex は `Tool call blocked by PreToolUse hook: ` を返す)が、codex の `UserPromptSubmit` が exit 2 を同じに扱うか、`{"decision":"block","reason":…}` を stdout に出す形を要るかは測っていない。**下の `CODEX-BLOCK` probe がそれを取る。** 実測の結果どちらであっても script は1本のままでよい ── 拒否の出し方は分岐の中に収まる。**測る前に形を決め打たない** ── `MECHANISM-OBSERVED` は codex 面の拒否を「exit 2、または exit 0 と stdout の `{"decision": "block"}`」のどちらでも拒否と読む。片方に固定した検査は、`CODEX-BLOCK` が測るより先に答を書いてしまい、実測が違えば正しい実装を赤にする(seats round 54、assumption 席)。逆に**通す**側は両方を要求する ── exit 0 かつ stdout に block の決定が無いこと。常に決定 JSON を書く gate は codex の全 session を拒む gate であり、そちらは exit code だけでは見えない。

Phase 5 の done_criteria 観測(例2)は、これを**両面について**読む。合わせて次の2つの名前と形を Phase 5 に渡す ── Phase 5 の `OBSERVED` はこの2つを前提に書かれている。(a) marker: `~/.local/state/agent-harness/doc-ops/<session_id>.ran`(`mark_ran.py` が作る ── 落ちるのは doc-ops の走行で**最初に成功した** tool 呼び出しの後で、`PostToolUse` は成功した呼び出しにしか発火しないため。観測1がこの path を名指し、`OBSERVED` は親 directory と `.ran` 拡張子でそれが `mark_ran.py` の産物かを判定する)。(b) 拒否 log: `~/.local/state/agent-harness/doc-ops/refusals.log`(`doc_ops_gate.py` が拒否ごとに1行追記。行は `<YYYY-MM-DDThh:mm:ssZ> session=<id> event=<hook_event_name> tool=<name|-> seq=<n>` ちょうど ── 時刻は UTC で末尾 `Z`、`seq` は session ごとに1から、session を名指さない stdin での拒否は**書かない**。`event=` が面を決める ── claude 面は `PreToolUse`、codex 面は `UserPromptSubmit` で、後者には `tool_name` が無いので必ず `tool=-` になる。Phase 5 の観測2は `tool=` を、観測2bは `event=` を判定材料にする)。回復手順を踏んだ場合にだけ `_dev/plan/doc-ops-skill.observed.md`(`phase 4: ...` 行。踏まなければ存在しない)。

matcher は `Bash` ではなく `*`(全 tool)にする。owner の done_criteria は「最初の**一手**で拒まれる」で、rika-chan の step 0 が必ず Bash から始まるとは限らない(引数が path でない走行では Read が先に来うる)。`*` なら最初の一手が何であれ掛かる。

**先に測る。** Claude Code の skill frontmatter hook は仕様が新しく、この repo に先例が無い(`grep -l '^hooks:' skills/*/SKILL.md` は空 ── 確認済み)。実装の前にこの2つを実測する:

```bash
cd ~/harness/agent-harness
mkdir -p _dev/plan/doc-ops-skill.probe
cat > _dev/plan/doc-ops-skill.probe/echo_hook.py <<'PY'
#!/usr/bin/env python3
import json, sys, pathlib
raw = sys.stdin.read()
out = pathlib.Path(__file__).with_name("hook-stdin.json")
out.write_text(raw)
try:
    keys = sorted(json.loads(raw).keys())
except Exception as exc:
    keys = [f"unparsed: {exc}"]
print("keys:", keys, file=sys.stderr)
PY
```
この script を一時的な skill の frontmatter hook に置いて1回起動し、`hook-stdin.json` に `session_id` が入るかを見る。測る対象は2つ: (a) PreToolUse hook の stdin JSON が session を一意に名指す field を持つか、(b) `once: true` の**外れ方**が文書どおりか ── Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**。つまり「1回走ったら外れる」のではなく「**成功した**1回で外れ、exit 2 で塞いだ走行は残る」。probe は両方を見る: 通した hook が次の tool 呼び出しで走らないこと、**exit 2 で塞いだ hook は次の tool 呼び出しでも走ること**。`_dev/plan/doc-ops-skill.probe/` は測定用で、commit しない(Phase 4 の commit 後に `rm -rf` する)。

**`CODEX-BLOCK` ── codex の `UserPromptSubmit` が何で止まるかを測る。** claude 面と、codex 面の `PreToolUse` が exit 2 + stderr で塞ぐことは測れている(codex は `Tool call blocked by PreToolUse hook: ` を返す)。codex の `UserPromptSubmit` について測っていないのは**拒否の出し方**で、候補は2つ ── (i) exit 2 + stderr、(ii) stdout に `{"decision": "block", "reason": "..."}`。後者が在ることは binary 内の schema `user-prompt-submit.command.output` が `"decision": {"enum": ["block"]}` と `reason` を持つことで判っているが、前者が同時に効くかは判らない。probe はこの2つを別々に試す:

```bash
cd ~/harness/agent-harness
mkdir -p _dev/plan/doc-ops-skill.probe
cat > _dev/plan/doc-ops-skill.probe/block_exit2.py <<'PY'
#!/usr/bin/env python3
import sys
print("probe: refusing via exit 2", file=sys.stderr)
sys.exit(2)
PY
cat > _dev/plan/doc-ops-skill.probe/block_json.py <<'PY'
#!/usr/bin/env python3
import json, sys
json.dump({"decision": "block", "reason": "probe: refusing via decision json"}, sys.stdout)
sys.exit(0)
PY
```

それぞれを `~/.codex/hooks.json` の `UserPromptSubmit` に1本だけ置き(この計画の gate とは別 id にして、測り終えたら外す)、**その hook を trust してから**(下の Escalation)`codex exec 'say OK'` を1回ずつ走らせる。見るのは2つ ── turn が始まらないこと、そして `reason` の文字列が owner の目に入ること。(i) と (ii) の**両方が止める**なら gate は (i) を採る(claude 面と同じ出し方で、script の分岐が1つ減る)。(i) だけが止めるなら (i)、(ii) だけなら (ii)。**どちらも止めなければ計画の穴**で、owner へ返す(可視条件: 2本とも turn が進んで model が `OK` を返す)── そのときは codex 面で順序を強制する道がこの機構には無いということで、frame の問いに戻る。

測れた場合の実装 ── 両側が同じ session 識別子を hook の stdin から取るので、環境変数を推測しない:

- `skills/doc-ops/scripts/mark_ran.py`: **claude 面の marker 係。**stdin の JSON から session 識別子を読み、`~/.local/state/agent-harness/doc-ops/<id>.ran` を作る。codex 面では frontmatter hook が載らないので この script は走らない ── そちらは `doc_ops_gate.py` の `UserPromptSubmit` 枝が同じ file を置く。この script に `--self-test` は要らない ── 同じ3点(作る・二度目も成功する・識別子が無ければ exit 2)を、下の `MECHANISM-OBSERVED` が tmpdir を `HOME` に見立てて**外から**確かめる。
- `skills/rika-chan/reference/doc_ops_gate.py`: **両面で走る1本。**stdin の JSON から `hook_event_name` を読み、面ごとに次のとおり分かれる。
  - `PreToolUse`(claude 面): **綴りを見ない。**この hook は rika-chan を起動した session にしか登録されないので、走っていること自体が既に絞り込みである。同じ識別子で marker を見て、無ければ stderr に `run the doc-ops skill first` を出して exit 2、在れば exit 0。ここで綴りを見ると、最初の一手がその綴りを含まない走行で exit 0 =「成功した走行」となり `once: true` が hook を外す ── gate が自分を解除する。
  - `UserPromptSubmit`(codex 面): `prompt` を読む。**先に marker、あとで gate。** `doc-ops` の綴りが在れば同じ識別子で marker を置く(codex 面にはこれ以外に marker を書く経路が無い)。次に `rika-chan` の綴りを見て、在れば marker を確かめ、無ければ exit 2、在れば exit 0。**どちらの綴りも無ければ何もせず exit 0** ── この hook は config 層装填で codex の全 session の全 prompt に掛かるので、ここを素通りさせないと codex 全体を止める gate になり、out_of_scope を破る。
  - marker を置くのは `mark_ran.py` と同じ path・同じ形(`~/.local/state/agent-harness/doc-ops/<session_id>.ran`)で、冪等。**書くのが2箇所になることは意図している** ── claude 面は doc-ops 自身の `PostToolUse` が、codex 面はこの gate が置く。読む側は1つの path しか知らない。**拒んだときは1行追記する** ── `~/.local/state/agent-harness/doc-ops/refusals.log` へ `<YYYY-MM-DDThh:mm:ssZ> session=<id> event=<hook_event_name> tool=<name または -> seq=<n>` の形で(`<event>` は stdin の `hook_event_name` そのまま ── 両面の schema で必須の field なので必ず在る。Phase 5 の観測2は面ごとにここを読み分けるので、定数を書く gate ではその判定が空になる。`<name>` は stdin の JSON の `tool_name` をそのまま。key が無ければ `-` ちょうど ── この2択以外を書かない。`UserPromptSubmit` には `tool_name` が無いので codex 面の行は必ず `tool=-` になる)(時刻は UTC・末尾 `Z` 固定。offset 形式や tz 無しを許すと、読む側が aware と naive を比べて `TypeError` になる ── Phase 4・Phase 5 とも正規表現で `Z` を要求する)(field 名を付けるのは Phase 5 が正規表現1本で解けるようにするため。`seq` は、その session について log に既に在る行数 + 1 ── 拒否は `once` で1回に絞られない(exit 2 は「成功した走行」ではないので hook は外れず、doc-ops を通すまで毎 tool 呼び出しで拒み続ける)ので、その session の log は `1`・`2`・`3`… と伸びる。`seq=1` の行が**最初の拒否**であることは変わらないので、Phase 5 の観測2はその `seq=1` を要求して「**最初の**一手で拒まれた」ことを見る ── 伸びること自体は観測2の判定を弱めない(要求は「`seq=1` の行が在る」であって「`seq=1` の行しか無い」ではない)。数えているのが本当に session ごとの連番であることは Phase 4 の probe が見る ── 同じ session で二度拒ませて `1`・`2` を要求するので、`seq` に定数を書く gate はそこで赤になる(1回しか拒ませない probe では定数と区別が付かない)。追記に失敗しても拒否そのものは変えない。log は証拠であって門ではない)。この log が、別 session で起きた拒否を機械で確かめる唯一の手掛かりになる(Phase 5 の観測2)。stdin が session を名指さないときは exit 2 で、log には**書かない** ── 帰属先の session が無い行を残すと、Phase 5 の観測2が session ごとに数える `seq` が狂う。この script にも `--self-test` は要らない ── marker の有無で exit が 2/0 に分かれることは、下の `MECHANISM-OBSERVED` が外から確かめる。
- `skills/doc-ops/SKILL.md` frontmatter:
  ```yaml
  hooks:
    PostToolUse:
      - matcher: "*"
        hooks:
          - type: command
            command: "python3 $HOME/.claude/skills/doc-ops/scripts/mark_ran.py"
            once: true
  ```
- `skills/rika-chan/SKILL.md` frontmatter:
  ```yaml
  hooks:
    PreToolUse:
      - matcher: "*"
        hooks:
          - type: command
            command: "python3 $HOME/.claude/skills/rika-chan/reference/doc_ops_gate.py"
            once: true
  ```

doc-ops 側は PostToolUse にする ── skill が起動して最初に**成功した** tool 呼び出しの後に marker が落ちる。`PostToolUse` は文書で 「**After a tool call succeeds**」と定められており(https://code.claude.com/docs/en/hooks の event 表)、**失敗した呼び出しでは発火しない**。これは機構を壊さない ── `once` は成功した走行でしか外れないので、doc-ops の最初の何手かが失敗している間 hook は装填されたまま残り、最初の成功で marker が落ちる。落ちない世界は「その session の doc-ops 走行で tool 呼び出しが1つも成功しなかった」ときだけで、hot path の4手は script を走らせるので、そこまで行けば必ず1つは成功している。`mark_ran.py` は成功すれば exit 0 なので、`once: true` はここでは素直に効く(**成功した**1回で外れる)。この計画が要るのは「成功しなかった呼び出しでは hook が残る」ことだけで、**その呼び出しがどの event に行くかは要らない** ── `PostToolUseFailure` は「実行が始まってから落ちた」呼び出しだけを受け、実行**前**に弾かれたもの(未知の tool 名、schema 検証や tool 固有の検証で落ちた入力、permission の拒否)は受けない(同 docs: 逐語で `This event doesn't fire for tool calls rejected before execution: an unknown tool name, input that fails schema or tool-specific validation, or a permission denial.` ── seats round 58、outside 席が `url_resolves` で当てた)。どちらの落ち方でも `once: true` は外れない(外れるのは**成功した**走行だけ)ので機構は変わらないが、**`PostToolUseFailure` を「失敗は全部ここで見える」根拠に使ってはいけない**。rika-chan 側の gate は逆で、拒むときに exit 2 を返すため hook は**外れない** ── その非対称が `once` の定めそのものである。Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**。

**Acceptance**: 下の Validation が JSON を直接流し込んで、marker 無しで拒み・mark 後に通し・別 session では拒み・二度目の mark も通り・session 不明では拒むことを観測する。拒否 log の `event=` と `tool=` が payload そのもの(claude 面の2本は `PreToolUse` で `Bash`・`Read`、codex 面の1本は `UserPromptSubmit` で `-`)であることまで見る ── 定数を書く gate でも行の**形**は満たしてしまい、Phase 5 の観測2が面ごとに読み分ける判定が空になるため。**codex 面の分岐が実在すること**も見る ── rika-chan を名指さない `UserPromptSubmit` の prompt が素通りし、名指した prompt が拒まれる。**通過と拒否は、どちらも同じ2つの形で読む** ── 拒否は exit 2 か、exit 0 + stdout の `{"decision": "block"}` のどちらか(codex のどちらが効くかは未実測で、決め打つと正しい実装を赤にする)。したがって通過は「exit 0」ではなく「**exit 0 かつその block 形でない**」。ここを exit code だけで読んでいた間、exit 0 のまま全 prompt を塞ぐ gate が3本の通過 probe を素通りした(seats round 55、coldread・attacker・citation 席が同じ穴を別の経路で指した)。前者が拒まれる gate は codex の全 session を止める gate で、out_of_scope を破る。両 SKILL.md の frontmatter が上の `hooks:` block を **1字違わず**持ち、かつ両 file が HEAD の姿に**行の追加だけ**で到っている(足された行は hooks block と、doc-ops 側の hot path 1行に尽きる ── HEAD に在った行の書き換えも削除も赤)、`skillctl.py validate --all` が通り、`registry.toml` の skill 名の集合が基線の集合に `doc-ops` を足したものと一致する ── 基線から消えた名前が無く、増えた名前は `doc-ops` と、`observed.md` がその1行**だけ**からなる行で `phase 4: foreign skill <名前> added to registry.toml outside this plan` と名指し、**かつその名前を `registry.toml` に入れた commit の subject がこの計画の形(`<type>(doc-ops): <what> (phase N)`)ではない**ものだけ ── observed.md の行は主張なので、`git log -S` で裏を取ってから通す。範囲では決まらない: 別 session の commit も、この計画を走らせている間に打たれれば範囲に入る。この Phase が rika-chan に足す新しい生きた file(`doc_ops_gate.py`)に6役の語が1つも無く、この Phase が rika-chan で触った file が `SKILL.md` とその gate の2つに尽きる ── Phase 2 の `RIKA-CLEAN` はこの Phase の前に走り終えているので、ここで見なければ新しい file はどの検査にも掛からない。この Phase は機構が**宣言され、codex 面へ配られた**ことまでを見る(`CODEX-HOOK-INSTALLED` が `~/.codex/hooks.json` を読んで確かめる ── 配っていない hook は、Phase 5 の観測2b が owner に trust を頼む相手にならない)── 実際に rika-chan の最初の一手が拒まれることは live session でしか観測できないので、Phase 5 の観測2がそれを担う。

**Validation**: Phase 0〜3 と同じく1つの python process にまとめる。script は `--self-test` を自分で名乗るだけでは信用しない ── 同じ script が独立に JSON を流し込んで、marker が本当に落ちるか、gate が本当に exit 2 を返すかを見る(`--self-test` は script と同じ人が書くので、`print("ok")` だけの stub でも通ってしまう)。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase4.py
```
期待: exit 0 で、stdout が `MECHANISM-OBSERVED HOOKS-DECLARED CODEX-HOOK-DECLARED CODEX-HOOK-INSTALLED HOTPATH-MARK RIKA-VOCAB-OK SKILLS-DELTA-DOC-OPS VALIDATE-ALL-OK` の8語ちょうど。`CODEX-HOOK-DECLARED` と `CODEX-HOOK-INSTALLED` は別の主張である ── 前者は「宣言が計画どおりで、render がそれを codex 面へ出す」、後者は「その render が `~/.codex/hooks.json` に実際に張られている」。`render_harness.py --check` も `runtime_expected()` も symlink を張り替えないので、前者だけが緑の状態では codex はまだ古い render を読んでおり、Phase 5 の観測2b が owner に「配ってもいない hook を trust しろ」と頼むことになる(seats round 55、coldread・assumption 席)。`MECHANISM-OBSERVED` が両 script の `--self-test` を置き換える ── 同じ script が JSON を流し込んで、marker 無しで exit 2、mark 後に exit 0、別 session では exit 2、二度目の mark も exit 0、session を名指さない stdin では mark・gate とも exit 2 の6点を直接見る。両 script に `--self-test` は要求しない ── Targets の test 欄も `MECHANISM-OBSERVED` を挙げる。挙げたまま走らせないと、誰も検査しない約束が計画に残る。この顔ぶれと順番は検査 script の末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

判定は件数ではなく**名前の差**なので、基線を取ったあとに別 session が別の skill を足していても、その名前がそのまま `skills added since the baseline` に並んで出る ── 何が増えたか見えるので、基線 file を書き換えて辻褄を合わせる必要が無い(件数で持つと、基線を実測値に直した瞬間に検査は「基線+1」を要求し続けて二度と緑にならない)。増えたのが別作業の skill だと `git log --oneline -- registry.toml` で確かめられたら、`_dev/plan/doc-ops-skill.observed.md` に `phase 4: foreign skill <名前> added to registry.toml outside this plan` をそのままの形で1行書く ── 判定を走行中に読み替えるのではなく、**この読み替えの条件を判定が最初から持っている**(その行が在る名前だけを除外し、在らなければ赤のまま)。計画 file も基線 file も書き換えない。記録先を観測 file にするのは、Phase 5 の decisions unit を待つと Phase 4 が Phase 5 に前方依存してしまうため(この計画は 0→1→2→3→4→5 の直列)。基線 file は書き換えない ── 基線を後から動かすと、それを読む他の Phase の判定が同時に緩む。

**Escalation**: **codex 面の hook は render して配っただけでは走らない ── owner が一度 trust するまで黙って寝ている。** ここで**止めて owner に返す**(この Phase の停止条件の1つ)。codex は hook ごとに `~/.codex/config.toml` の `[hooks.state."<hooks.json の絶対 path>:<event の snake_case>:<i>:<j>"]` を見て、そこに `enabled = true` と `trusted_hash` が立っているものだけを走らせる。実測 2026-09-24、owner の `~/.codex/config.toml`: `session_start:0:0` の entry だけが `enabled = true` を持ち、`user_prompt_submit:0:0` の entry は `trusted_hash` を持つが `enabled` を持たない。**付与は対話的な操作なので、この計画は自動化しない** ── 唯一の迂回は `codex --dangerously-bypass-hook-trust` で、これは計画に書かない(その flag で走らせた観測は「配れば効く」ことの証拠にならず、Phase 5 の観測2bが証明しようとしている当のものを迂回する)。返すときに添えるのは3つ: render された `~/.codex/hooks.json` の絶対 path、`[hooks.state]` に立つべき key の綴り(`<その path>:user_prompt_submit:<i>:<j>`)、そして trust を与えたあとに `CODEX-BLOCK` probe を1回走らせて実際に止まることを見る、という次の手。**trust を与える前に Phase 5 の観測2bを依頼してはいけない** ── 拒まれないのが当たり前なので、観測が「gate が効いていない」ことの証拠として読まれてしまう。実測で PreToolUse hook の stdin に session を一意に名指す field が無かった場合 ── これは計画の穴。owner へ、次の2案と選択の可視条件を添えて返す: (a) marker を session ではなく `cwd` + mtime TTL で持つ(同じ repo で doc-ops を通してから N 分以内なら通す。可視条件: 実測で session field が無く、かつ `cwd` が両 hook の stdin に在る)、(b) 機構を諦めて rika-chan の hot path 冒頭に1文だけ置く(可視条件: 実測で `cwd` も無い)。**どちらも下流の代償を持つので、案そのものと一緒に代償を出す。** (a) はこの Phase の Produces である `<session_id>.ran` を消す ── その名前は Phase 5 の観測1・観測2・観測3が逐語で読んでいるので、(a) を採るなら Phase 5 の3観測を `cwd` + TTL の marker で書き直すところまでが1つの案であり、計画に戻って両 Phase を同時に直す(executor が Phase 4 だけ替えると Phase 5 が必ず落ちる)。(b) は Global Constraints の「rika-chan に残る `doc-ops` の言及は frontmatter の hook だけ」と owner の said#2「rikachanにそもそも書かない」を破るので、plan 階の選択ではない ── これは frame の問い(outcome と constraint が変わる)なので、owner へは「grill に戻す必要がある」と添えて返す。

**When it does not work**: **hook が一度も発火しない**場合、**workspace trust は疑わない**。Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の "Hooks in skills and agents")が **skill** の frontmatter hook について定めているのはこうである ── **Frontmatter hooks in a project skill follow the same workspace trust rule as hooks in settings files. Claude Code registers them when you or Claude invoke the skill, including in a `-p` run in a folder you haven't trusted.** つまり信頼していない folder でも登録される。「信頼の dialog を受けてから走る」と定められているのは同じ節の**次の段落**で、そちらは **project subagent** の frontmatter hook についてである ── **Frontmatter hooks in a project subagent run only after you accept the workspace trust dialog for the folder the agent file came from. A `-p` session doesn't count as accepting it.** 掛かる対象が違う。さらにこの計画の hook は *project* skill にすら載らない ── 配るのは `~/.claude/skills/rika-chan`(user 面の symlink。Phase 5 の `SYMLINK-OK` がそれを見る)で、project skill の trust 規則は最初から掛からない。だから「信頼していないから走らない」という 逃げ道はここには無く、無反応は**そのまま実体の問題**である ── 下の `matcher` の道へ直行する。(この段落は seats round 48 の citation 指摘で書き直した。以前はここに「まず workspace trust を 疑う」と書き、根拠として上の2文を1文に混ぜた「Frontmatter hooks follow workspace trust rules—they run after you accept the workspace trust dialog」を引いていた。出典にその文は無く、skill hook については向きが逆だった。同じ頁からの引用でも、**どの段落がどの部品について述べているか**まで写さないと、引用の形をした作り話になる。)gate が毎 tool 呼び出しで走るのは異常ではなく**文書どおり**である ── exit 2 で塞いだ走行は `once` の言う「successful run」ではないので hook は外れず、doc-ops を通すまで拒み続ける(Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**)。marker が置かれたあとは gate が即 exit 0 を返し、その成功で hook が外れる。`mark_ran.py` 側も冪等なので、`once` の挙動が文書と違った場合(可視条件: probe で、通したあとの hook が次の tool 呼び出しでも走る)も害は無い ── `once` に依存せず script が冪等であることで吸収する。`matcher: "*"` が受け付けられない場合(可視条件: `skillctl validate` ではなく実測 probe で、`*` を置いた hook が1度も発火しない)は、ここで**止めて owner に返す** ── `matcher: "Bash"` に落とすのは Phase 4 の Produces(「最初の tool 呼び出しが拒まれる」)と done_criteria 例2(「最初の**一手**で拒まれる」)をどちらも弱める変更で、executor が黙って選んでよい範囲を越える。Escalation の (a)(b) と同じ形で、次の2案と可視条件を添えて owner へ返す: (c) matcher を rika-chan が実際に最初に呼ぶ tool 名に固定する(可視条件: probe で `Bash` の名指しなら発火する。代償: 最初の一手が Read の走行では素通りする)、(d) matcher 行を tool 名ごとに複数並べて全 tool を覆う(可視条件: probe で名指し matcher を複数宣言でき、どれも発火する)。`$HOME/.claude/skills/...` が解決しない場合(可視条件: probe で hook は発火するのに command が `No such file or directory` で落ちる)は、**止めて owner に返す** ── `hooks:` block は Global Constraints の「逐語で固定した文言」で、`HOOKS-DECLARED` がそれを1字単位で照合している。直すには計画側の `want` も同時に変えることになり、計画が自分を検証できなくなる。返すときに候補を1つ添える: command を `skillctl.py install` が張る symlink の実体 path(`skills/doc-ops/...` の絶対 path)にする案。probe の出力は `_dev/plan/doc-ops-skill.observed.md` に1行残してから返す。hook が exit 2 を返しても Claude Code が止めない場合は、gate の役割を果たせていないので Escalation の (a)(b) と同じ穴として owner へ返す。

---

### Phase 5: 参照追従・install・decisions・done_criteria の観測

**Targets**:
- modify: `docs/decisions/README.md`(format pointer の path)
- modify: `docs/decisions/relations/README.md`(同)
- modify: `scripts/check_decision_records.py`(docstring の path)
- modify: `skills/rika-chan/reference/runtime.md`(21行目の path)
- modify: `docs/STATUS.md`(5行目の path。下の追記と同じ commit)
- modify: `skills/doc-ops/reference/doc-sync.md`(10行・12置換 ── 旧 path・rika-chan step 0・global CLAUDE.md 依存)
- modify: `skills/doc-ops/reference/doc-governance-detail.md`(133行目の rika-chan への pointer)
- modify: `skills/doc-ops/reference/six-role-rules.md`(2箇所)
- modify: `skills/doc-ops/reference/scaffold.md`(3箇所)
- modify: `skills/doc-ops/reference/check_six_roles.py`(2行目 docstring のみ)
- create: `_dev/plan/doc-ops-skill.subs.py`(`_dev/plan/doc-ops-checks/phase5.py` の `OLDP =` 行から `SUBS` の閉じ `]` までをそのまま写した file。手順1が読み、`SUBS-EXACT` がその script の表と突き合わせる)
- create: `docs/decisions/units/d-ah-<clock>.md`(1件)
- create: `docs/decisions/relations/r-ah-<clock>.md`(1件、`supersedes` → `d-ah-20260918-004`)
- create/modify: `_dev/plan/doc-ops-skill.observed.md`(**Phase 2・4 が既に作っている場合がある** ── Global Constraints の1番の道を通った Phase 2 の行と、Phase 4 の `foreign skill` 行が入っている。上書きせず、4節を**末尾に追記**する)
- modify: `docs/TODO.md`
- test: `python3 scripts/check.py`

**Interfaces**:
  - Consumes: Phase 1〜4 のすべて。Phase 2・4 が残した `_dev/plan/doc-ops-skill.observed.md`(在れば ── 上書きせず追記する。無ければこの Phase が作る)。その file に `phase 2: owner ruling kept at <path> :: <その行の逐語>` が在れば、**その path を下の decisions unit の本文で名指す**(Phase 2 の「When it does not work」がこの Phase に渡す唯一の義務。下の `LEDGER-GREW` が、行が在るときだけ unit の中にその path を探す)。特に `skills/doc-ops/reference/doc-governance-detail.md` の新 path と、Phase 4 が宣言した hook。Phase 0 の基線 file から `units <n>`・`relations <n>`・`grokops <hex>`・`herdrops <hex>`・`todoline <hex>` の5行(いずれも2 field、第2 field を読む)。Phase 0 の `_dev/plan/doc-ops-skill.baseline.records.txt` から `units/` と `relations/` で始まる行の集合 ── 新しく増えた record は、この集合との**差**で特定する。
  - Produces: repo 全体で `harness/global/reference/doc-governance-detail.md` を指す生きた参照が0。`~/.claude/skills/doc-ops` と `~/.agents/skills/doc-ops` の symlink が どちらも `skills/doc-ops` の実体へ解決する(`registry.toml` の `targets = ["claude", "codex"]` が両面を宣言しており、`install` は宣言された target 全部に張る)状態。done_criteria の2例の観測記録。

**1. 移設で宙吊りになった参照を直す。** 直すのは2種類だけ ── (a) 動いた file を指す path、(b) 動いた pass / skill の名前。規則・閾値・手順・判定の文言は1字も変えない(out_of_scope「置き場所を動かすだけ」)。`docs/decisions/units/`・`docs/decisions/*.md`(日付 prose)・`docs/archive/`・`_dev/plan/` は凍結された記録なので書き換えない(append-only。`d-ah-20260918-004` の `supersedes` relation がその役を果たす)。

**置換の表は下の Validation の `SUBS` が持つ ── 逐語の文字列はそこ1箇所にしか無い。** ここで散文として書き写すと2箇所になり、片方だけ直したときに食い違いが黙って通る。この手順は「`SUBS` を上から順に当てる。各 entry の `old` は、その file に**表が言う回数ちょうど**(`n`)現れること ── `n` は1とは限らず、2 と 3 の entry がある。数が合わなければ**何も書かずに止まる**」と読む。

写すのは `SUBS` の list literal だけではなく、**`OLDP =` の行から `SUBS` の閉じ `]` までの block 全体** ── 表は `OLDP`・`NEWP`・`DS`・`SR`・`SC`・`DG`・`WK` を使っていて、これらは list の外で定義されている。list だけ写した file は `NameError` で読めない。当て方:

```bash
cd ~/harness/agent-harness
python3 - <<'PY'
import pathlib, sys
# SUBS は doc-ops-checks/phase5.py と 1 字も違わない同じ表。片方を直したら両方直す
# ── `SUBS-EXACT` が HEAD から逆に当て直して byte 単位で突き合わせるので、
# 食い違えばその場で赤になる(黙って通る経路は無い)。
exec(pathlib.Path("_dev/plan/doc-ops-skill.subs.py").read_text(encoding="utf-8"))
bad = []
# 先に全部数える。1件でも合わなければ1 byte も書かない ── 途中まで当てた木を残さない。
for path, old, new, n in SUBS:
    c = pathlib.Path(path).read_text(encoding="utf-8").count(old)
    if c != n:
        bad.append(f"{path}: {c} occurrences of {old[:60]!r}, the table says {n}")
if bad:
    print("\n".join(bad), file=sys.stderr); sys.exit(1)
for path, old, new, n in SUBS:
    q = pathlib.Path(path)
    # replace の回数は指定しない ── 表の `n` 件すべてを一度に置き換える。
    # str.replace は置換後の text を読み直さないので、新しい文字列が旧文字列を
    # 含む entry(`reference/detectors.md`)でも二重に当たらない。
    q.write_text(q.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
print(f"applied {sum(n for *_, n in SUBS)} replacements from {len(SUBS)} entries "
      f"over {len({s[0] for s in SUBS})} files")
PY
```

`_dev/plan/doc-ops-skill.subs.py` は Phase 0 の Targets には無い ── この Phase が `_dev/plan/doc-ops-checks/phase5.py` の `OLDP` 〜 `SUBS` を**そのまま写して**作り、同じ commit に入れる(Targets に載せてある)。写し違いは `SUBS-EXACT` が `SUBS` と `OLDP` の値そのものを比べて捕まえ、写した範囲が正しいことは同じ検査が AST で見る ── この file は `exec` されるので、表のほかに実行される文が1つでも在れば赤 ── module の本体が単純な名前への代入だけからなり(写す範囲に在るのは `OLDP` `NEWP` `DS` `SR` `SC` `DG` `WK` `SUBS` の8つ。数は固定しない)、どの代入の値も何かを呼ばないこと、そして `OLDP` と `SUBS` が在ること。

対象は **10 file・22行・25置換**、内訳と理由:

- **repo 側 5 file・各1置換**(旧 path → `skills/doc-ops/reference/doc-governance-detail.md`): `docs/decisions/README.md:9`、`docs/decisions/relations/README.md:5`、`scripts/check_decision_records.py:10`(docstring)、`skills/rika-chan/reference/runtime.md:21`、`docs/STATUS.md:5`。
  - `runtime.md` は rika-chan に残る file だが、置き換える語に6役の禁止語は1つも無い(skill 名と file 名だけ)ので Global Constraints の「生きた面に6役の語を残さない」には触れない。
  - `docs/STATUS.md` は「各 session で書き直す」role なので凍結記録ではない。path だけ直し、文の主張は変えない。
  - `harness/global/CLAUDE.md` と `harness/generated/AGENTS.md` の各1箇所はこの Phase では触らない ── Phase 3 が bullet ごと消し、`render_harness.py` が生成物を作り直したときに一緒に消えている。
- **`skills/doc-ops/reference/doc-sync.md` 10行・12置換**(3行目に2つ、38行目に2つ当たる)。この file は rika-chan の step 0 と global CLAUDE.md の四役定義に名指しで依存していて、どちらも移設で消える。3・7・13・15・24・25・30・38・45・46行目。38行目と45行目の `reference/detectors.md`(2箇所)と38行目の `sh detect.sh`(1箇所)だけは**repo 相対**に書き換える ── 検出表は rika-chan に残り、両 skill が共有する正典なので複製しない。
- **`skills/doc-ops/reference/six-role-rules.md` 2行・3置換**(1つ目の行に2つ当たる)。
- **`skills/doc-ops/reference/scaffold.md` 3行・3置換**。見出しの番号 `1.` も落とす ── 節が1つしか残らないため。
- **`skills/doc-ops/reference/doc-governance-detail.md` 133行目・1置換**。Phase 2 が rika-chan 側の節を消したので、この pointer は宛先を失っている。
- **`skills/doc-ops/reference/check_six_roles.py` 2行目・1置換**、docstring のみ。code は1行も触らない ── 下の Validation が `--self-test` と `SUBS-EXACT` の両方で裏を取る。

「行」と「置換」を分けて数えるのは、同じ行に2つ当たる箇所が3つ(doc-sync の3行目・38行目、six-role-rules の1行目)あるのと、同じ文字列が1 file に何度も現れる箇所があるため ── 行数だけ数えると当て漏れが見えない。`skills/doc-ops/reference/list_six_role_targets.py` には宙吊りの参照が無い(確認済み)。

**2. install。** `python3 scripts/skillctl.py install doc-ops` で `~/.claude/skills/doc-ops` を張る。

**3. doc-ops を実際に使って記録する。** ここから先は、この作業自身を doc-ops の hot path に通す ── done_criteria の例1「新規決定を1つ作って **skill を使うと**、その決定が unit記録として1ファイル落ち、todo の完了行が片づく」が要求しているのは、記録を手で書くことではなく skill を走らせることなので、install 済みの `/doc-ops` を起動し、その hot path の指示どおりに次を行う:

- decisions unit を1件、`python3 scripts/new_decision.py unit` で書く(英語、本文は stdin、`id` 行と title 行は書かない)。必須 field は `question choice rejected unknown-then retrigger provenance`(`id` は script が書く)。`question` は**逐語で**「Where should the six governance roles live, now that rika-chan carries them and global CLAUDE.md defines them?」── 下の Validation がこの文字列と完全一致で新 record を名指すので、1字変えると特定に失敗する。`now that` 以下は決定**前**の現状(これから変える側)を述べる節であって、決定内容ではない。決定は `choice` が持つ。`choice` は doc-ops への移設と global の引き金1行と rika-chan の hook ── この3つは**逐語で**次の3句を含めて書く: `the six governance roles move to skills/doc-ops`、`harness/global/CLAUDE.md keeps only the trigger line`、`rika-chan keeps only the frontmatter hook`。3つの場所を名指すだけでは決定の**向き**が決まらない(「global と rika-chan に残し、doc-ops は採らない」と書いた choice も同じ3語を含む)ので、下の Validation はこの3句を1つずつ当てる。句の前後に自分の文を足すのは自由。`rejected` はこの plan の「採らなかった案」から3つ。`unknown-then` には skill frontmatter hook の挙動がこの repo で初採用であること。`retrigger` は「Claude Code の skill hook 仕様が変わる」「rika-chan が6役を見る必要が再び出る」。`provenance` は `model=claude-opus-5[1m]` と この plan の path と grill の state slug を含む1行。`_dev/plan/doc-ops-skill.observed.md` に `phase 2: owner ruling kept at <path> :: <逐語>` の行が在れば、その `<path>` を unit の本文のどこかで名指し、owner 裁定としてそのまま残したことを1行書く ── Phase 2 はそれを surface する先をこの unit と決めている。行が無ければ書かない(通らなかった道について書かせない)。unit も relation も、field の中身まで全部英語で書く ── `LEDGER-GREW` が両 file の全行を走査して、かな・カナ・漢字が1字でも在れば赤にする(Language policy)。`confirmation` は Phase 0〜4 の Validation が出した label を**全部**並べる ── 重複を畳んだ38個ちょうど: `PRECONDITION-CLEAN`・`CLEAN`・`SELFTEST-1-OK`・`SELFTEST-2-OK`・`CHECK-OK`・`BASELINE-OK`・`RECORDS-OK`・`TODO-PLANTED`・`BYTE-IDENTICAL-4`・`EXTRACTS-VERBATIM`・`SKILLMD-OK`・`REGISTRY-OK`・`VALIDATE-OK`・`HOOKS-TEST-HOOKS`・`HOOKS-TEST-UNEXPECTED`・`HOOKS-TEST-OTHER`・`SKILLCTL-TESTS-OK`・`RIKA-CLEAN`・`REPOSHAPE-EXACT`・`STEPS-RENUMBERED`・`CODE-UNCHANGED`・`NO-COLLATERAL`・`TESTS-OK`・`TRIGGER-EXACT`・`NO-ROLE-NAMES`・`NO-RIKA-MENTION`・`GLOBAL-SHAPE-OK`・`RENDER-OK`・`BUDGET-OK`・`RENDER-TESTS-OK`・`MECHANISM-OBSERVED`・`HOOKS-DECLARED`・`CODEX-HOOK-DECLARED`・`CODEX-HOOK-INSTALLED`・`HOTPATH-MARK`・`RIKA-VOCAB-OK`・`SKILLS-DELTA-DOC-OPS`・`VALIDATE-ALL-OK`。下の Validation は `confirmation` を `[A-Z][A-Z0-9-]+` で token に割り、その集合が**この38個ちょうど**であることを見る ── 足りなければ赤、余分な全大文字語が1つでも在れば赤(部分集合で見ると、書き落とした `confirmation` も、`FAKE-PROOF` のような在りもしない label を足した `confirmation` も通る)。だから `confirmation` には label 以外の全大文字語を書かない ── 役を語りたいときは小文字で `todo`・`status` と書く。**この Phase の Validation が出す12個(`SUBS-EXACT`・`NO-LIVE-OLD-PATH`・`DOCOPS-SELF-CONTAINED`・`WALKER-STILL-OK`・`RIKA-CLEAN-FINAL`・`GLOBAL-SHAPE-FINAL`・`SYMLINK-OK`・`LEDGER-GREW`・`OBSERVED`・`COMMITS-OK`・`LEDGER-OK`・`FINAL-CHECK-OK`)も当然書かない** ── まだ走っていないし、書けばその Validation が自分の出力を検証することになる。書いてあれば余分として赤になる。Phase 5 の最後の1つを `CHECK-OK` ではなく `FINAL-CHECK-OK` と呼ぶのは、Phase 0 の `CHECK-OK`(必須)と名前が衝突して「必須かつ禁止」になるのを避けるため。
- relation を1件、`python3 scripts/new_decision.py relation` で書く: `subject` = 新 unit の id、`type: supersedes`、`object: d-ah-20260918-004`、`provenance` は unit と同じ形式。
- `docs/TODO.md` の Active から、Phase 0 が置いた `- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill.` の行を取り除く(完了したので decisions へ移った)。これが done_criteria 例1の「todo の完了行が片づく」の実体。
- `docs/STATUS.md` に1段落追記(この作業の現況)。**英語で書く** ── global の Language policy が governance ledger を英語と決めており、STATUS はその1つ(この file は現に全文が英語)。段落は `doc-ops` を名指し、空白を除いて 80 字以上書く。下の `SUBS-EXACT` が、挿入 block が空でないこと・`doc-ops` を含むこと・80 字以上あること・仮名や漢字が無いことを見る ── 「1段落足した」だけでは 空行1本でも通ってしまう。

**4. done_criteria を観測する。** `_dev/plan/doc-ops-skill.observed.md` に、次の**4節**をこの見出しで書く(観測2bは said#21 の裁定で足した codex 面の節。下の `OBSERVED` が4本の見出しを行として逐語で当てるので、数も綴りもここと揃っていなければならない)。`- marker:` `- unit:` `- relation:` `- session:` の各行は **path(または id)だけ**で終える(`- session:` は観測2・観測2b・観測3がそれぞれ1本ずつ持つ ── 計3本) ── 下の `OBSERVED` はこの4行を `^- <key>:[ \t]*(.+?)[ \t]*$` で読むので、行末に註を足すとそれが path の一部として読まれる(空白を含む path が在りうるので、値は行末まで取る ── 行末の空白だけは落とす)。`- marker:` に書くのは `mark_ran.py` がこの走行で落とした file の絶対 path。**観測2を採る前に** `readlink ~/.claude/skills/rika-chan` を読み、この repo の `skills/rika-chan` を指していることを確かめる ── 指していなければ拒まれるのは Phase 4 が gate を足していない古い複製で、観測にならない(可視条件: symlink でない、または別の実体を指す)。その場合は `python3 scripts/skillctl.py install rika-chan --replace` を走らせてから観測する:

```markdown
## observation 1: a decision routed by doc-ops
- marker: ~/.local/state/agent-harness/doc-ops/<session>.ran
- unit: docs/decisions/units/d-ah-<clock>.md
- relation: docs/decisions/relations/r-ah-<clock>.md
- todo: <`git diff -- docs/TODO.md` の出力をそのまま貼る。`-- P1: Move the six governance roles` で始まる削除行を含むこと>

## observation 2: rika-chan refused without doc-ops
- session: <その session の識別子(gate が stdin から読むのと同じ値)>
<新しい session で /rika-chan を doc-ops を通さずに起動したときの、最初の一手が拒まれた出力をそのまま貼る。`run the doc-ops skill first` の文字列を含むこと>

## observation 2b: rika-chan refused on codex without doc-ops
- session: <その codex thread の識別子(gate が stdin の `session_id` から読むのと同じ値)>
<新しい codex session で `$rika-chan` を doc-ops を通さずに打ったときの、拒まれた出力をそのまま貼る。`run the doc-ops skill first` の文字列を含むこと>

## observation 3: rika-chan ran clean after doc-ops
- session: <観測1の marker が名指すのと同じ session の識別子>
<doc-ops を通してから同じ session で /rika-chan を走らせたときの返りを、**連続した1続きのまま逐語で**貼る(要約も、飛ばしての継ぎ接ぎも不可 ── 下の検査は transcript との部分文字列一致で見るので、継ぐと当たらない)。6役の語を1つも含まないこと。`- session:` 行を除いて、空白を除いた字数が200以上>
```

観測1が **marker file の path** を含むのは、「記録が変わった」ことと「doc-ops を**使って**変えた」ことが別の主張だから ── unit と relation と TODO の差分だけでは、手で書いても同じものが出る。marker は Phase 4 の `mark_ran.py` が hook から落とす file で、doc-ops が起動しなければ存在しない。下の Validation はこの path を読み取り、`~/.local/state/agent-harness/doc-ops/<session>.ran` の形であることと、**mtime がこの作業の窓の中にある**ことを見る ── `skills/rika-chan/SKILL.md` を最後に触った commit(= Phase 4 の commit)より新しく、新 unit の id が示す書込時刻より60秒以上は新しくない。窓の下端に file の mtime ではなく commit の時刻を使うのは、checkout も rebase も作業 tree の mtime をその時刻に書き換えるから ── mtime で測ると、branch を切り替えただけで古い marker が新しく見え、逆に正しい marker が古く見える。上限を0にしないのは、marker を落とすのが PostToolUse hook で、unit を書いたその tool 呼び出しの**あと**に発火しうるため。加えて、marker の名前(= session id)で `~/.claude/projects/*/<id>.jsonl` が1本引けることと、**その transcript の中で doc-ops が実際に起動されている**ことを見る ── 起動の形は2つ在り、どちらも実測した: owner が打つ `/doc-ops` は `type` が `user` の行に `<command-name>/doc-ops</command-name>` として残り(この機械の transcript 全体で 369件、うち `/rika-chan` が13件)、model が呼ぶ場合は `type` が `assistant` の行に `{"type": "tool_use", "name": "Skill", "input": {"skill": "doc-ops"}}` として残る。file が在るだけの検査では、実在する session の名前で marker を手で置けば path の形も mtime も窓も満たせてしまう。起動の時刻は transcript に在るので、順序も見る ── その marker を落とした起動(marker の時刻以前で最新の起動)が、**新 unit の id が示す書込時刻**より前であること ── unit の側に mtime を使わないのは、走行中に別 session が checkout・rebase すれば作業 tree の mtime が書き換わり、順序が逆に見えるから。id(`d-ah-YYYYMMDD-HHMMSS`)は `new_decision.py` が書込時の時計から作る**中身**なので、file を動かしても変わらない。ただし id は書込時刻そのものではなく**上限**で、同じ秒が埋まっていると `allocate()` は空く秒まで最大120秒ぶん先へ振る(`new_decision.py:72`・`:164-166` を実測)── その幅のぶん、手で書いたあとの起動が id より前に見える。幅は外から測れるので `write_window()` が id の秒から**埋まっている秒が続く限り**遡って下端を出し、起動がその下端より後で id 以前という帯に落ちたときは、緑にも赤にもせず帯を名指して人に返す(衝突が無ければ下端 == id で帯は空、つまりふつうの走行では何も変わらない)。marker の側は `~/.local/state/` に在って git の管理外なので mtime でよい。session の中で最古の起動と比べると、古い起動が1本在るだけで「記録を手で書いたあとに通した」形が素通りするので、比べる相手はこの1本に取る。**この検査が決めないこと**: 記録の**中身**を doc-ops が書いたかどうかは決まらない ── 押さえているのは、古い session の marker を貼る・存在しない session を名乗る・doc-ops を一度も起動していない session の名前を使う・記録を書いたあとに起動する、の4つ。**`docs/TODO.md` の行が消えた順序も決まらない** ── 例1は「skill を使うと unit が落ち、todo の完了行が片づく」だが、機械が見るのは最終状態(HEAD と tree のどちらにもその行が無いこと)だけで、起動より**前**に消した走行も通る。unit と違って `docs/TODO.md` には id のような書込時刻が中身に無く、残るのは mtime だけ ── そして mtime は checkout と rebase で動くので(`unit_written()` の註)、順序の根拠にならない。unit の側は id で順序が決まるので、例1の2つの成果のうち**片方は順序まで、片方は最終状態まで**が機械の判定範囲。TODO の行を先に消してから doc-ops を通すのは、hot path の指示に反するが検査は通る。

観測3は outcome の例「rikachan を走らせても6役の話が1行も出ない」を直接見る。観測1・2だけでは、**拒まれない**走行が実際に何を喋るかを誰も見ていない ── Phase 2 の静的走査は file の中身を見るだけで、走行の**返り**は見ていない。

観測2・2b・3は別 session を要する。他のすべてを終えてから owner に依頼する(Escalation 参照)。**観測2と3は Claude Code の session、観測2bは codex の session で行う** ── done_criteria の例2が「claude 面と codex 面の両方で」を要求しているので、片面だけの観測ではこの Phase は閉じない。

読む跡が面ごとに違う。観測2の transcript は `~/.claude/projects/<slug>/<id>.jsonl` で、拒否は Claude Code の skill frontmatter hook が `PreToolUse` で出す。観測2bの跡は codex の rollout `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*-<thread id>.jsonl` で、拒否は `harness/config/hooks.toml` から render された config 層の hook が `UserPromptSubmit` で出す。**rollout の名前に thread id が入ることは実測した**(2026-09-24: `$rika-chan` を打った走行が `rollout-2026-09-24T18-38-33-01a0d2fe-def7-7723-8845-356d129a97f0.jsonl` に落ち、その `session_meta` の `session_id` が `01a0d2fe-def7-7723-8845-356d129a97f0`)。だから観測2bの `- session:` から rollout を1本引ける。

**観測2bで owner が打つのは `$rika-chan` である。** codex で skill を明示的に呼ぶ綴りがこれで、このとき codex は SKILL.md の本文を prompt へ展開してから model を走らせる(Phase 4 の Produces の実測)。gate が `UserPromptSubmit` に居るのは、その展開より前に入る唯一の場所だからで、観測2bはその順序が実際に効くことを見る。

> **未決 ── owner の裁定を要する(seats round 50、coldread 席)。** done_criteria の例2は「rikachan を skill なしで走らせると最初の一手で拒まれる」で、**面を限定していない**。上の1文はそれを Claude Code の面だけに狭めている。狭める根拠として計画が持っているのはsaid#10「rikachanのskill自体にまずこのskillを走らせろというhookを追加する」 ── owner が名指した機構(skill frontmatter の hook)が Claude Code のものである、という**読み**である。読みであって owner の言葉ではない。一方 `registry.toml` の `targets = ["claude", "codex"]` は計画自身が両面へ配ると宣言しており、配られる面のうち片方では done_criteria の例2が成り立たない。
> 選択肢は2つで、**計画が黙って選んでよい幅を越えている**:
> (i) この計画のまま ── 狭めを said#10 の読みとして明示し、codex 面は `SYMLINK-OK` が「同じ file が配られる」ところまでを見る。可視条件: owner が「codex 面で rika-chan を起動していない」と言うとき。
> (ii) codex 面にも順序を強制する ── 「採らなかった案」の工事を採る。可視条件: owner がcodex 面でも rika-chan を起動しており、そこでも拒まれてほしいと言うとき。そのときは装填の粒度(config 層か plugin)が done_criteria と食い違うので、**この計画ではなく新しい frame として grill に返す**。
> **owner の裁定(2026-09-24、said#21「codex 面にも効かせる（grill に戻る）」): (ii)。** 上に書いた可視条件どおり、(ii) は out_of_scope と done_criteria を変えるので、この計画では settle せず**新しい frame として grill に返した**。frame は settle して戻り(done_criteria に「── claude 面と codex 面の両方で。」が足された)、この計画はその frame で引き直してある ── だから上の2択はもう開いていない。**以下の段落は観測2(claude 面)のものである。観測2b(codex 面)は同じ形で、読む跡だけが違う。** 観測2は貼り付け text なので、それだけでは「本当に拒まれた」ことの機械証拠にならない ── Phase 4 の gate script が拒否のたびに `~/.local/state/agent-harness/doc-ops/refusals.log` へ1行追記するので、下の Validation は**その session の entry を読んで**5つを見る: (a) `<ISO8601 UTC> session=<id> tool=<..> seq=<n>` の形の行がその session について在り、(b) そのうち少なくとも1つが Phase 4 の commit より新しく、(c) その新しい行に `seq=1` が在り、(d) その `seq=1` の行が `tool=-` ではない ── `-` は payload が tool を名指さなかった証で、gate script に手で JSON を流したときの姿だから、hook 経由の拒否なら呼ばれた tool の名前が載っている、(e) その session id で transcript(`~/.claude/projects/*/<id>.jsonl`)が1本引ける。mtime だけを見ると、空の log や `touch` しただけの log が通る ── 実際に entry を parse する。`seq=1` は log の**中で**最初というだけで、それだけでは「rika-chan の最初の一手」にならない ── gate が5手目で初めて発火しても seq は1になる。実体は transcript で数える: rika-chan の起動と その拒否の**間**にある tool 呼び出しが1手以下であること(拒まれた呼び出しそのものが transcript に残るかは実測できていない ── deny する hook がまだ無いため ── ので、残らない場合の0手と残る場合の1手の両方を許し、2手以上を赤にする。1手を許しても「1手目が通って2手目が拒まれた」形は入り込まない ── hook は `matcher: "*"` と `once: true` で逐語に固定してあり、1手目を通したなら2手目にはもう走らないので拒否 entry が生まれないから)。gate はその session で doc-ops を通すまで毎 tool 呼び出しで走る ── exit 2 は `once` の言う「successful run」ではないので hook が外れないため(Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**)。だから log の行はその session で複数本になりうる。観測2が要求するのは `seq=1` の行が**在る**ことで、それが唯一の行であることではない。加えて、その session に marker(`<id>.ran`)が**無い**ことと、transcript でも doc-ops を一度も起動していないことを見る ── marker は消せるが起動は残る。さらに、その session の transcript で `doc_ops_gate.py` を shell から打っていないことも見る ── log の行を書くのは gate script 自身なので、同じ session で手で叩いていれば hook 由来と見分けられない。**この検査が決めないこと**: 別 session・別端末から script を叩いて行を作った場合までは見えない ── log は判定される側が動かせる file なので、そこから先は観測を書く側の誠実さに委ねる。機械が決めるのは「rika-chan を起動し、doc-ops を一度も起動せず、その起動より後に `seq=1` の拒否行を持つ session が実在する」ところまで。

観測3も同じ形で裏を取る。字数では「走行の返りかどうか」は決まらないので、見るのは**観測1の marker が名指す session** ── その session に marker が在り(doc-ops を通した)、その session について refusals.log に entry が1つも無い(一度も拒まれていない)こと。貼り付け本文については、空でないこと・6役の語を含まないこと(役の**名前**は、大小も行も問わず**別々の2語**が在れば赤。1語は普通の英語として通し、path や file 名の中の語は数えない)・`- session:` 行を除いた部分が空白を除いて200字以上あること・観測3自身が `- session:` で観測1の marker と**同じ session** を名乗っていること・その session の transcript で rika-chan が実際に起動されていること・そして**貼り付けた text が、rika-chan 起動より後の どれか1つの発話の中に 連続した逐語として在ること**(両側の空白を畳んだ部分文字列。発話をまたいで継いだものは当たらない)を見る。加えて、起動より後の発話**すべて**を6役語彙で走査し、同じ発話ごとに役の**名前**の並べ方も見る ── 貼り付けだけを見ると、汚い返りのあとに無関係なきれいな発話を貼れば通るから。役名の判定は2本立てで、(a) 同じ行に別々の2語が**20字以内で隣り合う**なら大小を問わず赤(実測した語の距離は、列挙が `Todo and Status`=9、`It routes to TODO, STATUS, decisions and archive.`=6/8/14 なのに対し、役の話ではない `the status of the sweep is clean and the archive is old`=37)、(b) text 全体で**役の綴りのまま**(`TODO`/`STATUS` は大文字、残り4つは小文字)の別々の2語が在れば赤 ── (a) で大小を問わないのは `Todo and Status` の形を落とすため、(b) で問うのは `status` という普通の英語1語で長い返りが赤にならないようにするため。字数の下限が要るのは、空でないだけの検査は2字で通るから ── 実際に `ok` の2字がこの検査を通った。字数だけでは足りないのは、条件を満たす 200字を書けばそれで通るから ── 貼り付けが**その走行の返り**であることは、transcript と突き合わせて初めて決まる。**この検査が決めないこと**: 貼られたのが走行の**全文**かどうかは決まらない ── 1つの発話の中で連続してさえいれば抜粋でも通る。機械が足すのは「その text をその session が rika-chan 起動後に一続きで喋り、その後の発話のどれも6役語彙を持たない」ところまで。

**Acceptance**: この Phase が書き換えた file が、HEAD の姿に `SUBS` 表(21 entry・25置換・10 file)を当てたものと 1 byte 違わない ── `docs/STATUS.md` だけは1段落の挿入を許し(挿入は1箇所だけ、挿入 block は空でなく、`doc-ops` を名指し、空白を除いて80字以上で、ASCII の外の字母を持たない)、表の外の file が変わっていたら `observed.md` の `phase 5: added ...` 行が無い限り赤。`docs/decisions/` と `docs/archive/` は prefix ごと免除せず、HEAD に在った record の変更を赤にする(append-only)。`_dev/plan/doc-ops-skill.observed.md` も同じく追記だけ ── HEAD の姿がそのまま頭に残っていること。`docs/TODO.md` は HEAD から Phase 0 の1行だけが消えた姿(行 diff がちょうど1つの delete で、消えた行がその1行)。凍結記録(`docs/decisions/units/`、日付 prose、`docs/archive/`、`_dev/plan/`)を除く、git が見せる file(追跡済み + 未追跡で無視対象でないもの)の中に、旧 path `harness/global/reference/doc-governance-detail.md` を指す行が0。doc-ops の reference/ が `rika-chan` も `global CLAUDE.md` も名指さない(上の 22行・25置換を当てた結果。共有する検出表を repo 相対で指す3箇所だけは例外で、その例外も「許した文字列を取り除いた残り」で再検査する)。移した `check_six_roles.py` の `--self-test` が `ok` のまま。`~/.claude/skills/{doc-ops,rika-chan}` と `~/.agents/skills/{doc-ops,rika-chan}` の4本が どれも この repo の同名 directory へ 解決する(rika-chan 側も見るのは、gate を足したのが repo の正本だけだから ── 複製が配られていれば 観測2は Phase 4 の成果を観測していない)。基線に無い record のうち、この plan の問いを**逐語で持つ** unit がちょうど1件 ── 名指しは問いだけで行い、`choice` は絞り込みに使わない(使うと、同じ問いを引いた2件目が「条件に合わない」として note に落ち、1件のまま緑になる。問いは計画が逐語で固定した1本なので、2件在ることは別件ではなく重複)── その1件について `choice` が3面を名指し計画の3句を逐語で持つこと、その unit を `subject` に持つ relation がちょうど1件(それ以外の新規 record は別 session のものとして stderr に note を出すだけで赤にしない ── 逐語一致で名指しているので取り違えは起きない)、消えた record は無く、新 unit の `question` field がこの plan の問いと逐語一致し `choice` が doc-ops を名指し `confirmation` field の全大文字語が Phase 0〜4 の label 38個と**過不足なく一致**し、新 unit と新 relation の全行が ASCII の外の字母を持たず、新 relation の `type`/`object`/`subject` が `supersedes` / `d-ah-20260918-004` / 新 unit id。`check_decision_records.py` が通る。Phase 0 が基線 file を足した commit から HEAD までのうち**この計画の Targets を触る** commit の subject が全部 `<type>(doc-ops): <what> (phase N)` の形で ASCII の外の字母を持たず、`(phase 0)` から `(phase 4)` が**1本ずつ**在る(Targets を触らない commit は 別 session のものとして素通し ── その「Targets」は6 Phase の Targets の和で、他 session が日次で追記する `docs/TODO.md` と `docs/decisions/units|relations/` だけを外してある。触る外来 commit は `observed.md` の `phase 5: commit <sha> is another session's :: <subject 逐語>` **行**でだけ免除 ── 行として当て、引用した subject が実物と1字でも違えば免除は効かず、自分の commit を免除すればその Phase の tag が欠けて赤になる)。この Phase の commit を打ったあと、同じ判定を単体で走らせた `COMMITS-FINAL-OK` が緑 ── そちらは `(phase 0)` から `(phase 5)` が1本ずつ。TODO から Phase 0 の行が消えている。grok-ops と herdr-ops の tree が基線と1 byte 違わない。観測 file が4節を持ち(各見出しが本文行ではなく見出し行として、file 全体にちょうど1本)、observation 1 が `<state>/<session>.ran` の形で窓の中の marker(**Phase 4 の commit** より新しく ── file の mtime は checkout と rebase で動くので使わない ── 新 unit の id が示す書込時刻より60秒以上は新しくなく、30分以上は古くない)と**新規と判定されたその unit・relation**を名指し、その marker の名前で transcript(`~/.claude/projects/*/<id>.jsonl`)が**ちょうど1本**引ける(0本は裏が無い、2本以上はどの走行か決まらない ── どちらも赤)。その transcript の中で doc-ops が実際に起動されており(`<command-name>/doc-ops</command-name>` か `Skill` tool_use。どちらの形も実測済み)、その起動が**新 unit の id が示す書込時刻**より前である(marker の時刻だけでは、手で書いた記録の直後に doc-ops を通した順序が通る。unit の側に mtime を使わないのは、走行中に別 session が checkout すれば作業 tree の mtime が動くから ── id は `new_decision.py` が書込時の時計から作る中身で、file を動かしても変わらない)。observation 2 が session を名指し、その session でも transcript がちょうど1本引け、refusals.log entry が Phase 4 の commit より新しく `seq=1` を含み、その `seq=1` の行が `tool=-` ではなく(`-` は gate script に手で JSON を流したときの姿)、その transcript で rika-chan が実際に起動されていて その起動より拒否が古くなく、起動と拒否の間の tool 呼び出しが1手以下(= 最初の一手)で、その session に marker が無く transcript でも doc-ops を一度も起動しておらず、shell から `doc_ops_gate.py` を打った跡も無い。observation 3 が `- session:` で観測1と同じ session を名乗り、本文が6役の語を含まず(役の**名前**は、大小も行も問わず**別々の2語**が在れば赤。1語は普通の英語として通し、path や file 名の中の語 ── `docs/archive/`、`TODO.md`、`docs/STATUS.md` ── は数えない)、`- session:` 行を除いた貼り付けが空白を除いて200字以上あり、その session の transcript で rika-chan が起動されていて、**貼り付けが rika-chan 起動より後の どれか1つの発話の中に 連続した部分文字列として在り**(両側とも空白を畳んで照合。発話をまたいだ継ぎ接ぎは当たらない。全文かどうかは決まらない ── 一続きの抜粋でも通る)、起動より後の発話のどれも6役語彙を持たず 同じ役名の判定にも当たらず、観測1の session に拒否 entry が1つも無い。`scripts/check.py` が緑。

**Validation**: Phase 0〜4 と同じく1つの python process にまとめる。

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase5.py
```
期待: exit 0 で、stdout が `SUBS-EXACT NO-LIVE-OLD-PATH DOCOPS-SELF-CONTAINED WALKER-STILL-OK RIKA-CLEAN-FINAL GLOBAL-SHAPE-FINAL SYMLINK-OK LEDGER-GREW OBSERVED COMMITS-OK LEDGER-OK FINAL-CHECK-OK` の12語ちょうど(`RIKA-CLEAN-FINAL` と `GLOBAL-SHAPE-FINAL` は Phase 2・Phase 3 が立てた状態を終了時にもう一度見る ── この計画は走行中の別 session の commit を許しているので、立てただけでは終了時の状態を保証しない)(最後を `CHECK-OK` と呼ばないのは、Phase 0 の `CHECK-OK` が新 unit の `confirmation` で必須になるため ── 同じ名前だと「必須かつ禁止」になる)。`LEDGER-GREW` の中に out_of_scope(「/grok-ops や /herdr-ops 本体の改修はしない」)の機械検査が入っている ── tree hash は path 込みなので、rename も空 file の追加も見える。`LEDGER-GREW` は `state` に新 unit と新 relation を置き、`OBSERVED` がそれを読んで「観測 file が名指したのは**その**record か」を照合する。順序があるので、この2つは同じ process の中でこの順に置く。この顔ぶれと順番は検査 script の末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**commit 後の最終確認。** 上の `COMMITS-OK` が走った時点では、この Phase の commit がまだ無い ── そのままでは最後の1本だけが誰にも読まれずに残る(Commit 節)。Validation script 全体の再実行は代わりにならない: `SUBS-EXACT` は HEAD と比べる検査なので、commit 後は HEAD が新しい姿になって必ず赤になる。だから **commit を打った直後に、範囲の判定だけを単体で**走らせる。判定は `COMMITS-OK` と同じで、違うのは下限が5本ではなく6本(Phase 0〜5 が各1本)であることだけ:

```bash
cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase5_commits.py
```

期待: exit 0 で、stdout が `COMMITS-FINAL-OK` の1語ちょうど。この command は commit message の形だけでなく、**載せ忘れ**も見る ── この計画の持ち分に未 commit の変更が残って いないこと、そして `OURS` からわざと外した3つ(`docs/TODO.md` と decisions の2 dir)に ついては **HEAD の側から**、この計画の question を逐語で持つ unit がちょうど1件、その unit を subject に持つ relation がちょうど1件、`docs/TODO.md` から P1 の行が消えている ことを見る(作業 tree を見る `LEDGER-GREW` は staging し忘れても緑になるため)。1件に絞れた2つの record は、HEAD の姿で `type`/`object`/`provenance` の `model=`/全行が ASCII の外の字母を持たないことまで読み直し、`confirmation` の38 label を HEAD の側で数え直し(顔ぶれは `checkset.labels()` が各 phase の検査 script の `WANT` そのものから読み出す ── ここと Phase 5 本体に手で写した一覧を2つ置いていた間、片方だけを直した round が在り、正しく書いた record が commit **前**の検査を通って commit **後**の検査に拒まれる状態になっていた。検査は凍結されているので executor に直す道は無い)、さらに **tree の姿が HEAD と1 byte 違わない**ことを見る ── 同一性は *今この瞬間* のものでしかないので(`LEDGER-GREW` のあとに disk を書き換えてその姿で commit すれば tree も HEAD もそろって嘘になる)、38 label は運ばれるのではなく HEAD で数え直す。`docs/TODO.md` は HEAD だけでなく tree にも P1 の行が戻っていないことを見て、さらに 基線 commit の姿と引き比べて **消えた行がその1行ちょうど**であることを見る(足された行は 他 session の日次追記として素通し ── この file を `OURS` から外した理由がそれ)。赤のときの直し方は **stderr の行が何を名指したか**で分かれる。この command は commit message の形だけでなく、載せ忘れ・record の件数や中身・`docs/TODO.md` の巻き添え・disk と HEAD の食い違いでも赤くなるので、どの赤でも `--amend` に行くのは間違い ── 直っていないまま履歴だけが書き換わる:
- `touches this plan's Targets but its subject is not` / `subject is not English` / `the plan's commits are not one per phase` ── commit message の形の話。`git commit --amend` で subject を `<type>(doc-ops): <what> (phase N)` の英語に直してから走らせ直す。
- `carries N path(s) that are not in phase M's Targets` ── その commit に別 Phase の path が載っている。Global Constraints の1番の道(`observed.md` に1行)を通っていないなら、その path を外して commit し直す。
- `still carry uncommitted changes after the phase 5 commit` ── 載せ忘れ。名指された path を `git add` して、**その path が属する Phase の commit**に `--amend` で畳む(新しい commit を積まない)。
- unit / relation を名指す赤(件数・`choice`・`confirmation` の38 label・`type`・`object`・`model=`・非英語) ── record の中身の話で、commit message は正しい。`new_decision.py` で書き直して Phase 5 の commit に `--amend` で畳む。id を手で付け替えない(`allocate()` が採番する)。
- `is in a commit but gone from the working tree` / `on disk is not what HEAD holds` ── disk と commit が 食い違っている。`git status --short` と `git diff HEAD -- <その path>` で**どちらが正しいか**を決めてから、正しい側を commit し直す。tree を HEAD に合わせて赤を消すのは、間違った側を選んだ場合に record を失う。
- `docs/TODO.md` を名指す赤 ── 基線 commit から消えた行がこの計画の1行ちょうどになるよう TODO を直して `--amend`。
- `the records this run added cannot be told` / `commits add ... expected 1` / `is not an ancestor of HEAD` ── 範囲そのものが引けていない。これは Phase 0 の基線か branch の形の問題で、commit を書き換えても直らない ── **止めて owner に返す**。

commit を書き換える道(`--amend`・`reset --soft`)はどれも**まだ push していない commit に限る**。可視条件に `git status` の文言は使わない ── 上流に追いついている branch は `Your branch is ahead of` も `have diverged` も出さないので(出るのは `Your branch is up to date with`)、その読み方では push 済みが素通りする。見るのは `git log --format=%H @{u}..HEAD`: 書き換えようとしている commit の sha がこの一覧に**在る**ならまだ push していないので書き換えてよく、**無い**なら既に上流に在るので **止めて owner に返す**。上流が設定されていなければ `git rev-parse --abbrev-ref @{u}` が `fatal: no upstream` で落ちる ── そのときは push 先が無いということなので書き換えてよい。1 Phase が既に2本に割れてしまっていた場合、`--amend` は tip の1本しか触れないので畳めない ── その2本が HEAD の直近2本で、かつ両方が上の一覧に在るなら `git reset --soft HEAD~2` で index に戻してから1本で commit し直す(可視条件: `git log --oneline -3` の上2本がその Phase の2本)。間に別 commit が挟まっているなら**止めて owner に返す**。`COMMITS-FINAL-OK` は Phase 5 の Validation が出す12語には入らない ── 走る時刻が違う別の command なので、新 unit の `confirmation` にも書かない。

**Escalation**: transcript の形(`~/.claude/projects/*/<session>.jsonl` の1行1 JSON、`type` と `message.content` と `timestamp`)は実測して書いたものなので、Claude Code 側が変えれば `invoked()` が0件を返し、正しい走行が赤になる。可視条件は「transcript 由来の赤だけが出て、marker も refusals.log の entry も貼り付けも揃っている」── そのときは `python3 -c "import json,sys;print(sorted(json.loads(open(sys.argv[1]).readline())))" <その jsonl>` で行の key を見る。形が変わっていればこれは計画の穴なので、検査を緩めて通すのではなく止めて owner に返す。観測2(rika-chan が doc-ops 無しで拒まれる)は別 session を要し、owner の手元でしか回らない。他のすべてを終え、`OBSERVED` 以外の全 label が緑になった時点で止め、owner に観測を依頼する。`git` が undo できない操作はこの Phase に無い。`skillctl install` は symlink を張るだけで、戻し方は **`skillctl.py rollback <transaction_id>`** ── `uninstall` という subcommand はこの script に無い(`skillctl.py:621-656` の parser が持つのは `inventory / validate / install / audit / rollback / adopt / adopt-state / doctor`)。この Phase は `install` を最大2回走らせる ── 手順2の `install doc-ops` と、手順4の precondition で `~/.claude/skills/rika-chan` が正本を指していなかったときの `install rika-chan --replace`。**別々の transaction** なので id も2つ在り、片方を戻してももう片方は戻らない。走らせた回ごとに控える。transaction id は `install` 自身が出す ── `skillctl.py install` の最後の行が `transaction=<id>`(`skillctl.py:691-692` の `if txid:` と `print`。`:683-689` は `manager.install(...)` の呼び出しそのもの)なので、走らせたときに控える。`audit` からは引けない: その行は `target` / `name` / `status` の3 field しか持たない(`skillctl.py:533-551`)。控え損ねた場合は `~/.local/state/agent-harness/transactions/*/manifest.json` のうち `operation` が `install`、`status` が `committed`、`actions[].dest` のどれかが `/doc-ops`(もう一方は `/rika-chan`)で終わる最新の1件がそれぞれ(`skillctl.py:272-278`・`361-431`)。

**ただし手順2の transaction は、この計画では普通に空になる。** Phase 4 の `harnessctl install --replace` が全 skill を張るので(Phase 4 の Targets)、doc-ops の link はその時点で既に在る。すると手順2は `OK claude/doc-ops already linked` を並べるだけで `actions` に何も積まず(`skillctl.py:372-379`)、それでも id は出る ── `_new_transaction` は dest を見る前に作られるため(`:361`)。**空か否かは走行前に決め打たず、手順2自身が出した行で読む。** doc-ops を名指す行が全部 `OK ... already linked` なら transaction は空で、**その id を rollback しても link は消えない。消す handle は Phase 4 の harnessctl group id**(`harnessctl.py:777-788`。skill 側と surface 側を1回で戻す)。1行でも `LINK` / `COPY` / `RETIRE` が出ていれば(`skillctl.py:382-384`・`413`)その id は実体を持ち、**その行が変えた分だけを戻す狭い handle はそちら** ── Phase 4 のあとに link が消えた、Phase 4 が doc-ops を張り損ねた、`codex_legacy` に旧実体が残っていた、といった走行でこうなる。Phase 4 の group id は全 skill と全 surface を1回で戻すので、狭い handle が在るのに広い方を引くのは巻き添えを出す。控え損ねたときの「`actions[].dest` が `/doc-ops` で終わる最新の1件」も同じ線で読む ── 空の transaction には当たらず、**当たらないのが正しい**。手順4の `install rika-chan --replace` は precondition が発火したときだけ走り、そのときは実際に張り替えるので `actions` が在り、id も実体を持つ ── こちらは従来どおり控えて使う。

**When it does not work**: 観測3が役名で赤になったときは、赤が**貼り付けについて**か**走行の返りについて**かで道が分かれる。可視条件は message の頭 ── `observation 3 is still discussing the six roles` なら貼り付けの範囲の話なので、6役語彙の `pat` が当たっていない限り、**同じ走行の別の一続き**を貼り直せば済む(走行はやり直さない)。`what the session said after rika-chan was invoked names the six roles` なら走行の返りそのものが2語を持っているということで、貼り直しでは直らない ── まず Phase 2 の取りこぼしを疑って `RIKA-CLEAN` の stderr を読み直し、それでも file の側に6役の記述が無ければ、残るのは「普通の英語として2語が並んだ」場合で、これは機械には分けられない。**判定を緩めて通さず、その2語を含む発話を引用して owner に返す** ── 通すかどうかは owner の判断。`check_decision_records.py` が新 unit を弾いたら、弾いた field を名指すはずなので、その field を埋める(埋められない値は推測せず `UNKNOWN`)。`provenance` は `model=` を含まないと必ず弾かれる(`VERSIONED_PROVENANCE_KEYS`)。`new_decision.py` は record を検証してから file を作るので、弾かれた回は id を消費せず何も残さない ── そのまま直して再実行してよい。`skillctl install doc-ops` が既存の path で落ちたら `--replace` を付ける(`install` の option、`skillctl.py:631`)。`NO-LIVE-OLD-PATH` が見知らぬ file を出したら、それは上の22行の数え落としなので、同じ規則(path だけ直す)で直す ── 除外に逃がさない。**例外は `harness/global/CLAUDE.md` と `harness/generated/AGENTS.md` の2つ**で、ここに旧 path が生きていたら Phase 3 の出力が間違っているということ ── この Phase は触らない(Phase 3 の `TRIGGER-EXACT`・`GLOBAL-SHAPE-OK`・`RENDER-OK` が byte 単位で固定した形を、あとから免除で書き換えると、固定を確かめた検査がもう走らない。`AGENTS.md` は `render_harness.py` の生成物でもあり、直し方は手で書き換えることではない)。**止めて owner に返す**(可視条件: `NO-LIVE-OLD-PATH` の stderr がこの2 path のどちらかを出す)── 免除の行を書いても検査は読まない。計画の Targets 節は書き換えず、Global Constraints の1番の道を通る: `_dev/plan/doc-ops-skill.observed.md` に `phase 5: added <path> (found by NO-LIVE-OLD-PATH)` を1行書き、その path と `observed.md` を同じ commit に入れる。直した file は `SUBS` 表に無いが、`SUBS-EXACT` は `observed.md` の `phase 5: added <path> (found by <label>)` 行が名指した path を表の外の変更として許すので、その1行を書けば緑になる ── 表そのものは書き換えない。唯一の例外は out_of_scope が名指す lane(`/grok-ops`・`/herdr-ops` 本体)に属する file で、その場合も `FROZEN` を書き換えない ── この計画 file は Phase 5 の Targets に無く、`_dev/plan/` はこの Phase が「書き換えない」と宣言した prefix そのものなので、走行中に計画を書き換えるのは自分の制約を破ることになる。**止めて owner に返す**(可視条件: 出た file の path が `skills/grok-ops/`・`skills/herdr-ops/`・`contracts/grok-ops`・`contracts/herdr-ops` のいずれかで始まる)。`FINAL-CHECK-OK` は Phase 0 の `CHECK-OK` と同じ迂回路を持つ ── `scripts/check.py` が無ければ、その4段(`scripts/check.py:16-19` の逐語)を label の中で直接並べる。片方だけが不在を吸収すると、Phase 0 が4段で緑になった走行がここで必ず赤になるので、**両方に同じ迂回路を置いてある**。ここでも散文の側で command を差し替えてはいけない(検査 script 末尾の `reg` が label の顔ぶれを見る)。`SYMLINK-OK` が別の実体を指していたら、その label が名指した skill について `python3 scripts/skillctl.py install <その skill 名> --replace` を走らせる ── skill 名を省いてはいけない。`install` は名前が空なら登録済みの**全 skill** を選ぶので(`skillctl.py` の `selected()`: `requested` が空なら `[self.skills[n] for n in sorted(self.skills)]`)、out_of_scope の grok-ops・herdr-ops まで張り直すことになる。`~/.claude/skills/<その名前>` は**手で消さない** ── 先に消すと skillctl の transaction が上書き前の姿を記録・退避できず、`rollback <transaction_id>` で戻せなくなる(Escalation が「戻せる」と言っている根拠がそこなので、手で消した時点でその主張が崩れる)。

---

## Phase の依存

Phase 0 → 1 → 2 → 3 → 4 → 5 の直列。

- 1 は 0 の後(sha256 の基線が要る)。
- 2 は 1 の後(消す節の行き先が先に在ること、かつ Phase 1 の `EXTRACTS-VERBATIM` が rika-chan 側の元 file をまだ読めること)。
- 3 は 1 の後(global から消える pointer の行き先)。
- 4 は 1 と 2 の後(Phase 1 が `skillctl.py` に `hooks` を通させ、両 SKILL.md が確定してから frontmatter を足す)。
- 5 はすべての後(移した file の中の pointer を直し、install し、doc-ops を実際に走らせて観測する)。
