# doc-ops skill 実装計画

**目的**: 6役(TODO / STATUS / decisions / archive / knowledge / rulings)の割り当てと整理の手順が `skills/doc-ops/` という独立 skill になり、`harness/global/CLAUDE.md` からも `skills/rika-chan/` からも6役の記述が1行も無くなる。
**方式**: grok-ops の先例(d-ah-20260918-006、`_dev/plan/grok-manual-skill.md`)と同型。現物は `git mv` で動かし、移動の瞬間は1 byte も書き換えない(sha256 で確かめる)。新規に書くのは SKILL.md の hot path と gate script だけ。移設で行き先が変わった pointer だけを Phase 5 で明示列挙して直す。rika-chan 側は削除のみ、ただし frontmatter に1つ hook を足して doc-ops 先行を機械で担保する。global には引き金1行だけ残す。
**入力 frame**(grill slot table `~/.local/state/agent-harness/grill/.claude-9dc7de5f7a-wAP-p1/state.json`、逐語):
- outcome ── 6役のdocの割り当てが /grok-ops や /herdr-ops と同型の独立した skill になり、global claude.md からも rikachan からも6役の記述が消える。例: rikachan を走らせても6役の話が1行も出ず、6役を見るには先にその skill を使う。
- constraint ── 四役は6役の内側として rikachan から丸ごと外す。reposhape は tree の形の仕事として rikachan に残る。global claude.md に残す記載は「新規決定があった時に skill を使う」の引き金1行だけで、6役の名前も定義も置かない。rikachan への言及も置かない(順序は rikachan 側の hook が担う)。
- out_of_scope ── /grok-ops や /herdr-ops 本体の改修はしない。rikachan 以外のエージェントへの展開もしない。6役の中身(何を TODO に書くか等)の作り直しもしない ── 置き場所を動かすだけ。
- done_criteria ── global claude.md が言語の決まりと引き金1行だけになり、rikachan に6役の記述が無く、6役の手順が独立 skill にある。例: 新規決定を1つ作って skill を使うと、その決定が unit記録として1ファイル落ち、todo の完了行が片づく。例: rikachan を skill なしで走らせると最初の一手で拒まれる。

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
- commit する path はこの作業のものだけを明示列挙する。`git add -A` しない。
- **走行中にこの計画 file を書き換えない。** `_dev/plan/doc-ops-skill.md` は Phase 0 の Targets にしかなく、後続 Phase はこれを正典として読む。これは Phase 5 の `COMMITS-OK` と最終 step が blob で見る ── Phase 0 の commit に在る計画 file と HEAD の計画 file が1 byte でも違えば赤(未 commit の変更だけを見る検査では、書き換えて commit した違反が素通りする。計画 file は Phase 0 の Targets なので、commit 検査の側でも持ち分の中に在る)。だから回復手順が「Targets に足す」「逐語で固定した文言を変える」と言う場面では、計画を編集するのではなく次の2つのどちらかを通る:
  1. **Targets の外の path を足して commit する**のは、その Phase の「When it does not work」がその path の**見つけ方**(どの label の stderr が出したか)を名指しているときに限り許す。足す側は `_dev/plan/doc-ops-skill.observed.md` に `phase <n>: added <path> (found by <label>)` の1行を書き、その path と `observed.md` を同じ commit に入れる。`observed.md` は Phase 2・4・5 の Targets に載っている ── これが「Targets だけを commit する」規則の中で Targets を広げる唯一の道で、広げた事実は必ず file に残る。この計画でその道を持つ Phase は**2つだけ**で、label も固定されている ── Phase 2 の `RIKA-CLEAN` と Phase 5 の `NO-LIVE-OLD-PATH`。検査(`OBSERVED_LABELS`)はこの2つの綴りしか免除として読まない ── 他の Phase で書いても、他の label 名で書いても免除にならない(任意の全大文字語を通すと、`(found by ANYTHING)` の1行で Targets の外の任意の path が commit に載る)。**path も範囲で閉じる**(`OBSERVED_SCOPE`)── 免除できるのはその label が実際に走査する面の path だけで、Phase 2 は `skills/rika-chan/` の下、Phase 5 は凍結記録(`docs/decisions/units/`・`docs/decisions/relations/r-`・`docs/decisions/20`・`docs/archive/`・`_dev/plan/`・`.worktrees/`)の外。out_of_scope の lane(`skills/grok-ops/`・`skills/herdr-ops/`・`contracts/grok-ops`・`contracts/herdr-ops`)と、Phase 3 が byte 単位で形を固定した2 file(`harness/global/CLAUDE.md`・`harness/generated/AGENTS.md`)は、どの label でも免除にならない ── そこは Phase 5 の「When it does not work」が**止めて owner に返す**と決めた先で、1行書いて通す先ではない。
  2. **逐語で固定した文言**(doc-ops の `description` と冒頭1段落と hot path の5手目、両 SKILL.md の `hooks:` block、global の引き金1行、Phase 5 の `QUESTION`)を変える必要が出たら、それは計画の穴 ── **止めて owner に返す**。その文言は Validation が逐語照合しているので、片方だけ変えれば必ず赤になり、両方変えれば計画が自分を検証できなくなる。
- decisions は unit 形式(`docs/decisions/README.md`、freeze pointer あり)。追記は `python3 scripts/new_decision.py unit`(id は書込時の時計から。ディレクトリを読んで採番しない ── d-ah-20260920-123138)。unit の必須 field は `id question choice rejected unknown-then retrigger provenance`(`check_decision_records.py:34` の `UNIT_FIELDS`)に、日付で効く `confirmation` を加えた8つ ── `VERSIONED_UNIT_FIELDS = (("confirmation", "20260731"),)`(`check_decision_records.py:54`)で、`_unit_fields_for()`(`:317`、呼び出しは `:486`)が id の日付 >= 20260731 のとき `confirmation` を足す。この作業の unit は今日の日付なので必ず要る。relation は `id subject type object provenance`(`:60` の `RELATION_FIELDS`)。`provenance` は `model=` を含むこと(`VERSIONED_PROVENANCE_KEYS`)。`d-ah-20260918-004` への `supersedes` relation を1件、別 file で書く。

## Commit

各 Phase は Validation が全部緑になってから、その Phase の **Targets に挙げた path だけ**を `git add` して1 commit にする。`git add -A` も `git add .` も使わない。commit message は英語、1行目は `<type>(doc-ops): <what> (phase N)` の形 ── 前半は この repo の既存 message に倣い、末尾の `(phase N)` は **0 から 5 の Phase 番号**をそのまま書く(例: `feat(doc-ops): extract the six-role reference into a skill (phase 1)`)。**1 Phase = 1 commit**。同じ Phase で直しが要ったら新しい commit を積まず `git commit --amend` に畳む。この規則は Phase 5 の `COMMITS-OK` が実際に見る ── Phase 0 が基線 file を足した commit から HEAD までのうち、この計画の Targets を触る commit の subject を全部この形と英語で照合し、**その commit が載せた path が全部その Phase の Targets に在ること**(判定は Phase ごとの表 `PHASE_TARGETS`。表の中で `docs/decisions/units/` と `docs/decisions/relations/` だけは prefix として読まない ── prefix で読むと、この走行の commit に別 session の record を何件でも載せられる。ここを通れるのは `LEDGER-GREW` が名指したこの走行の unit と relation のちょうど2件だけで、しかも Phase 5 の commit に限る。`skills/doc-ops/reference/` も同じ理由で prefix を畳み、6 file を1つずつ書いてある(`BYTE-IDENTICAL-4` が同じ顔ぶれを file 側でも当てる)。その Phase の「When it does not work」が指示して `_dev/plan/doc-ops-skill.observed.md` に `phase <n>: added <path> (found by <LABEL>)` と書いた path だけは、同じ commit に在ってよい ── 下の1番の道を通った走行が commit 検査で赤くならないようにするため。全 Phase の和で見ると、ある Phase の commit に別の Phase の Target を混ぜても和の中に在るので通ってしまう)を見て、さらに **`(phase N)` が 0〜4 について1本ずつ**在ることを見る(Targets を1つも触らない commit は別 session のものとして素通しする)。件数の下限ではなく Phase ごとの有無を見るのは、「5本以上」だと Phase 2 を2本に割って Phase 3 を打ち忘れても通るため。`(phase N)` を足すもう1つの働きは外来 commit との切り分けで、Phase 4 の `SKILLS-DELTA-DOC-OPS` は「その skill を registry に入れた commit の subject がこの形か」で「この走行のものか」を決める ── 別 session の commit も走行中に打たれれば commit 範囲には入るので、範囲では決まらない。`COMMITS-OK` が走る時点では Phase 5 自身の commit がまだ無いので、Phase 5 は commit を打った**あと**に同じ判定をもう一度単体で走らせる(Phase 5 の最終 step)── これで6本全部が読まれる。

commit 前に `git status --short` を読み、Targets の外の path が staged に入っていないことを目で確かめる。`scripts/git-hooks/pre-commit` が leak-check と decisions ledger の検査を走らせるので、`docs/decisions/` を触る Phase 5 の commit では `check_decision_records.py` が自動で走る。`--no-verify` は使わない。

Phase 0 は基線を読んで書くだけだが、生成する `_dev/plan/doc-ops-skill.baseline.txt` と この plan `_dev/plan/doc-ops-skill.md` は Phase 0 の commit に入れる ── 後続 Phase の検算がこの2 file を読むため。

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
- **codex 面(`~/.agents/skills/rika-chan`)にも順序 gate を足す** ── この計画では取らない。gate の仕組みは Claude Code の skill frontmatter hook で、codex 面に同じ強制を掛けるには別の仕組み(その runtime 側の起動経路に入る何か)が要り、Phase 4・5 の Targets にも Validation にも入っていない**別の工事**になる。owner の done_criteria(「rikachan を skill なしで走らせると最初の一手で拒まれる」)を Claude Code の面で満たすことがこの計画の範囲で、codex 面は**同じ file が配られる**ところまで(`SYMLINK-OK`)。仕組みは**もう未知ではない**(2026-09-24 に実測、Phase 4 の Produces 参照): codex は `~/.codex/hooks.json` の hook を、Claude Code と同じ入れ子の形で走らせる。`doc_ops_gate.py` は stdin の JSON を読んで exit 2 を返すだけなので、**script はそのまま使える**。取らない理由は実装が不明だからではなく、**装填の粒度が違うと振る舞いが変わる**から ── codex 側の hook は config 層(user / project / managed)か plugin に付くので、そこに置いた gate は **rika-chan を起動した session だけでなく、その config 層のあらゆる codex session のあらゆる tool 呼び出しで走る**。done_criteria が求めているのは「rikachan を skill なしで走らせると拒まれる」ことで、「codex を起動すると毎回 doc-ops を要求される」ことではない。この差は計画で吸収できる大きさではない(gate に「今 rika-chan が動いているか」を判定させる必要が出るが、codex の hook payload がそれを名指すかは未実測)。この案を選ぶ可視条件: owner が codex 面でも rika-chan を起動しており、そこでも順序を強制したいと言ったとき ── そのときはこの計画ではなく新しい frame として grill に返す(問うべきは「どう実装するか」ではなく「codex 全体に掛けてよいか」)。なお、その工事をするなら信頼の一手も要る ── codex の hook は `config.toml` の `[hooks.state]` に entry が立つまで走らないので、置いただけでは無言で不発になる。
- **移した file の中の旧 path 参照も「触らない」で通す** ── 通らない。移設後も `harness/global/reference/doc-governance-detail.md` を指す行が doc-sync.md に2箇所、抽出2 file(`six-role-rules.md`・`scaffold.md`)に1箇所ずつ、計4箇所残り、どれも存在しない path を指す死んだ参照になる(`doc-governance-detail.md` 自身にこの旧 path は**無い** ── `grep -c` で0。代わりに133行目が rika-chan の `repo-shape.md` と `check_six_roles.py` を指していて、Phase 2 がその節を消すので同じく宛先を失う。`SUBS` 表はこの行を別 entry で直す)。移動と pointer 追従を別 commit に分けて両方やる。

---

### Phase 0: 基線を測って固定する

**Targets**:
- create: `_dev/plan/doc-ops-skill.baseline.txt`
- create: `_dev/plan/doc-ops-skill.baseline.records.txt`
- modify: `docs/TODO.md`(Active 節に1行足すだけ)
- modify: `_dev/plan/doc-ops-skill.md`(この計画 file 自身。後続 Phase の検算が読むので Phase 0 の commit に入れる)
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
cd ~/harness/agent-harness
python3 - <<'PY'
import subprocess, sys
# `--porcelain -z` はこの計画が3箇所(ここ・`CLEAN`・Phase 5 の最終掃き出し)で使う唯一の
# 読み方で、空白を含む path でも壊れないことがその理由。使えない git なら迂回路を作らず
# **ここで止める** ── 3箇所に別々の行読み parser を配ると、rename record の形が `-z` と
# 行 mode で違う(`R  new\0old` と `R  old -> new`)ので、読み方が2つに割れる。
probe = subprocess.run(["git", "status", "--porcelain", "-z"], capture_output=True)
if probe.returncode != 0:
    print("`git status --porcelain -z` failed here, and this plan reads the working tree that "
          "way in three places. Stop and take it to the owner: no phase carries a second "
          f"parser. git said: {probe.stderr.decode(errors='replace').strip()[:200]}",
          file=sys.stderr)
    sys.exit(1)
# 許すのはこの計画 file 1つだけ。基線 file も TODO もまだ書いていないので、ここには出ない。
allowed = {"_dev/plan/doc-ops-skill.md"}
raw = probe.stdout.split(b"\0")
dirty, i = [], 0
while i < len(raw):
    rec = raw[i].decode(); i += 1
    if not rec: continue
    xy, path = rec[:2], rec[3:]
    if "R" in xy or "C" in xy:
        if i < len(raw) and raw[i]:
            src = raw[i].decode(); i += 1
            if src not in allowed: dirty.append(src)
    if path not in allowed: dirty.append(path)
if dirty:
    print("the working tree carries uncommitted paths outside this plan file:", file=sys.stderr)
    for d in sorted(set(dirty)): print("  " + d, file=sys.stderr)
    sys.exit(1)
print("PRECONDITION-CLEAN")
PY
```

`PRECONDITION-CLEAN` が出なければ Escalation(owner がまだ commit していない)。

**2. `docs/TODO.md` の Active 節に、この作業の行を1行足す**(英語、既存の書式に倣う。この file の見出しは `# Active` / `# Deferred` の**単一 `#`** で、Active 節とは `# Active` から `# Deferred` の直前まで ── 実測。既存の行は全部 `- P<n>: ` で始まるので、それに倣って `P1` を付ける):

```
- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill.
```

これは done_criteria の例1「todo の完了行が片づく」を実地で観測するための対象行で、Phase 5 の doc-ops 走行がこれを decisions へ移して消す。作業開始時点で TODO にこの作業の行が無いことは確認済み(`grep -i 'doc-ops' docs/TODO.md` が空)。

**3. 基線を書く。** tree hash は git が見せる file だけを、**path を含めて** digest する(path を含めないと rename と空 file の追加が見えない)。列挙は `git ls-files --cached --others --exclude-standard` ── 追跡済みに加えて、まだ commit されていない実 file も含み、`.gitignore` が弾く残骸だけが外れる。filesystem を直接歩かないのは、`__pycache__` や `.pytest_cache` が別 session の test 実行で増減して、repo の中身が変わっていないのに hash が動くため(実測: `skills/herdr-ops` は filesystem 上 43 file、git が見せるのは 20 file で、差の23はすべて `.gitignore` 済みの残骸)。Phase 5 はこの block と1字違わぬ同じ hash 関数を使う。

```bash
cd ~/harness/agent-harness
B=_dev/plan/doc-ops-skill.baseline.txt
: > "$B"
for f in skills/rika-chan/reference/check_six_roles.py \
         skills/rika-chan/reference/list_six_role_targets.py \
         skills/rika-chan/reference/doc-sync.md \
         harness/global/reference/doc-governance-detail.md; do
  echo "sha256 $f $(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$f")" >> "$B"
done
echo "bytes harness/global/CLAUDE.md $(wc -c < harness/global/CLAUDE.md | tr -d ' ')" >> "$B"
python3 - >> "$B" <<'PY'
import hashlib, pathlib, subprocess

def h(b): return hashlib.sha256(b).hexdigest()

# Language policy 節: 見出し行から次の "## " 見出しの直前まで。
g = pathlib.Path("harness/global/CLAUDE.md").read_text(encoding="utf-8").splitlines(keepends=True)
start = next(i for i, l in enumerate(g) if l.startswith("## Language policy"))
end = next(i for i in range(start + 1, len(g)) if g[i].startswith("## "))
print("langpolicy", h("".join(g[start:end]).encode()))
# 見出し `## Language policy` より上(title 行と空行)。Phase 3 は file 全体を
# 「この頭 + Language policy 節 + Documentation governance 見出し + 引き金1行」と
# 組み立て直して照合するので、頭の側も基線に要る。
print("globalhead", h("".join(g[:start]).encode()))

# repo-shape.md の 1..88 行に Phase 2 が入れる唯一の編集を当てた姿。
rs = pathlib.Path("skills/rika-chan/reference/repo-shape.md").read_text(encoding="utf-8").splitlines(keepends=True)[:88]
body = "".join(rs)
for a, b in (
    ("The four-role governance docs, README orientation, and secret discipline",
     "The README orientation and secret discipline"),
    ("- repo-docs: owns four-role governance, README/orientation content, and secret discipline.",
     "- repo-docs: owns README/orientation content and secret discipline."),
):
    assert body.count(a) == 1, a
    body = body.replace(a, b)
assert "four-role" not in body
print("reposhapebody", h(body.encode()))

# TODO の対象行。Phase 5 はこの行が消えたことを見る。
print("todoline", h(b"- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill."))

# git が追跡する file だけを path 込みで digest する。Phase 0 と Phase 5 で同一。
def tree(d):
    # --cached --others --exclude-standard: 追跡済み + まだ commit されていない実 file。
    # .gitignore が弾く残骸(`__pycache__/`、`.pytest_cache/`)だけが外れる。
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard", "--", d],
                         capture_output=True, check=True).stdout
    names = sorted({n.decode() for n in out.split(b"\0") if n})
    acc = hashlib.sha256()
    for n in names:
        acc.update(n.encode()); acc.update(b"\0")
        acc.update(pathlib.Path(n).read_bytes()); acc.update(b"\0")
    return acc.hexdigest()

print("grokops", tree("skills/grok-ops"))
print("herdrops", tree("skills/herdr-ops"))
PY
echo "units $(ls docs/decisions/units/*.md | wc -l | tr -d ' ')" >> "$B"
echo "relations $(ls docs/decisions/relations/r-*.md | wc -l | tr -d ' ')" >> "$B"

R=_dev/plan/doc-ops-skill.baseline.records.txt
{ ls docs/decisions/units | sed 's|^|units/|'
  ls docs/decisions/relations | sed 's|^|relations/|'
  python3 -c 'import tomllib,pathlib
for k in tomllib.loads(pathlib.Path("registry.toml").read_text())["skills"]: print("skills/" + k)'
} | LC_ALL=C sort > "$R"

python3 skills/rika-chan/reference/check_six_roles.py --self-test
python3 skills/rika-chan/reference/list_six_role_targets.py --self-test
python3 scripts/check.py
```

**Acceptance**: 手順1の時点で未 commit なのはこの計画 file 1つだけで、手順3のあとも Targets 以外に未 commit の変更が無く、両 self-test が `ok` を出し、`scripts/check.py` が exit 0。基線 file がちょうど**13行**(第1 field が `sha256` の4行、`bytes` の1行、2 field の8行)で、**13行すべての値が今ここで測り直したものと一致する**(sha256 4件・bytes・langpolicy・globalhead・reposhapebody・todoline・grokops・herdrops・units・relations)。`records.txt` が現在の一覧とちょうど一致する。`docs/TODO.md` の **Active 節の中に**この作業の行が在る。`baseline.records.txt` が sort 済みで、`units/` `relations/` `skills/` の3種がそれぞれ1行以上あり、他の prefix の行が無く、まだ `skills/doc-ops` を含まない。

**Validation**: 検査ごとに自分の失敗だけを持たせ、1つの python process でまとめて走らせる。shell の `&&` 連鎖は最後の command の exit code しか残さないので、前段が落ちても最後の検査が通れば block 全体が exit 0 になる。逆に、1つの `bad` を全検査で共有すると、無関係な検査が落ちただけで最後の label が出なくなる(実測で踏んだ)── label ごとに独立させる。Phase 1〜5 も同じ形。

```bash
cd ~/harness/agent-harness
python3 - <<'PY'
import difflib, hashlib, pathlib, re, subprocess, sys
ok, bad, reg = [], [], []

def label(name):
    """検査1つを登録する decorator。返り値が空なら緑、行が返れば赤。例外も赤。"""
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
# この計画の検査は3箇所で `tomllib` を読む(Phase 0 の RECORDS-OK、Phase 1 の
# REGISTRY-OK、Phase 4 の SKILLS-DELTA-DOC-OPS)。3.11 からの標準 library なので、
# 走り出す前に1度だけ確かめる ── 足りない python で走ると、3つの Phase が別々の
# 場所で ImportError を出し、原因が検査の中に埋もれる。各検査に迂回路を持たせる道は
# 取らない: block 末尾が `reg == WANT` で検査の顔ぶれを見るので、1つだけ外部 command に
# 替えることができない(実測: この機械の `python3` は 3.14.7 で、`tomllib` が在る)。
if sys.version_info < (3, 11):
    print("this plan's checks need python 3.11+ for tomllib; this interpreter is "
          f"{'.'.join(map(str, sys.version_info[:3]))}. Stop here and take it to the owner: "
          "three phases parse registry.toml with it, and no phase carries a way around it.",
          file=sys.stderr)
    sys.exit(1)

WANT = ['CLEAN', 'SELFTEST-1-OK', 'SELFTEST-2-OK',
        'CHECK-OK', 'BASELINE-OK', 'RECORDS-OK',
        'TODO-PLANTED']

BASE = "_dev/plan/doc-ops-skill.baseline.txt"
RECS = "_dev/plan/doc-ops-skill.baseline.records.txt"
TODO_LINE = "- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill."

def h(b): return hashlib.sha256(b).hexdigest()

def listing(*paths):
    args = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    if paths: args += ["--", *paths]
    out = subprocess.run(args, capture_output=True, check=True).stdout
    return sorted({x.decode() for x in out.split(b"\0") if x})

@label("CLEAN")
def _():
    # この Phase の Targets 以外に未 commit の変更が無いこと。
    allowed = {"_dev/plan/doc-ops-skill.baseline.txt",
               "_dev/plan/doc-ops-skill.baseline.records.txt",
               "_dev/plan/doc-ops-skill.md",
               "docs/TODO.md"}
    # --porcelain -z は path を NUL 区切りで出すので、空白や引用符を含む名前でも壊れない。
    # 各 record は "XY <path>"、rename だけ "XY <to>\0<from>"。
    raw = subprocess.run(["git", "status", "--porcelain", "-z"],
                         capture_output=True, check=True).stdout.split(b"\0")
    dirty, i = [], 0
    while i < len(raw):
        rec = raw[i].decode(); i += 1
        if not rec: continue
        xy, path = rec[:2], rec[3:]
        if "R" in xy or "C" in xy:
            if i < len(raw) and raw[i]:
                src = raw[i].decode(); i += 1
                if src not in allowed: dirty.append(src)
        if path not in allowed:      # 完全一致。部分一致で除外しない
            dirty.append(path)
    return ["uncommitted outside this phase's targets: " + ", ".join(sorted(set(dirty)))] if dirty else []

def selftest(name, script):
    @label(name)
    def _():
        r = subprocess.run([sys.executable, script, "--self-test"], capture_output=True, text=True)
        return [] if r.returncode == 0 and r.stdout.strip() == "ok" else \
               [f"rc={r.returncode} stdout={r.stdout.strip()!r}"]

selftest("SELFTEST-1-OK", "skills/rika-chan/reference/check_six_roles.py")
selftest("SELFTEST-2-OK", "skills/rika-chan/reference/list_six_role_targets.py")

@label("CHECK-OK")
def _():
    # `scripts/check.py` が無ければ、それが束ねている4段をそのまま並べる。迂回路を散文の
    # 側だけに書くことはできない ── この block の末尾は `reg == WANT` で label の顔ぶれを
    # 見るので、`CHECK-OK` を別 command に差し替えれば他が全部緑でも exit 1 になる。だから
    # 迂回路はこの label の中に持つ。4段は `scripts/check.py:16-19` の逐語。
    STAGES = [[sys.executable, "scripts/render_harness.py", "--check"],
              [sys.executable, "scripts/skillctl.py", "validate", "--all"],
              [sys.executable, "scripts/check_decision_records.py"],
              [sys.executable, "-m", "unittest", "discover", "-s", "tests"]]
    runs = ([[sys.executable, "scripts/check.py"]]
            if pathlib.Path("scripts/check.py").is_file() else STAGES)
    out = []
    for cmd in runs:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            out.append(f"{' '.join(cmd[1:])} exited {r.returncode}\n"
                       f"{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return out

@label("BASELINE-OK")
def _():
    # 桁数や型が合っているだけでは、基線が「測った値」である保証にならない。
    # 後続 Phase はこの file を正として1 byte 判定をするので、ここで13 key を全部引き直す。
    out = []
    rows = [r.split() for r in pathlib.Path(BASE).read_text().splitlines() if r.strip()]
    if len(rows) != 13:
        out.append(f"{len(rows)} rows, expected 13")
    want_sha = {"skills/rika-chan/reference/check_six_roles.py",
                "skills/rika-chan/reference/list_six_role_targets.py",
                "skills/rika-chan/reference/doc-sync.md",
                "harness/global/reference/doc-governance-detail.md"}
    sha_rows = [r for r in rows if r[0] == "sha256"]
    if {r[1] for r in sha_rows if len(r) == 3} != want_sha:
        out.append(f"sha256 paths {sorted(r[1] for r in sha_rows)} != {sorted(want_sha)}")
    for r in sha_rows:
        if len(r) != 3 or not re.fullmatch(r"[0-9a-f]{64}", r[2]):
            out.append(f"sha256 row is not 3 fields with a lowercase 64-hex digest: {r}"); continue
        live = h(pathlib.Path(r[1]).read_bytes())
        if live != r[2]:
            out.append(f"sha256 {r[1]}: baseline says {r[2]}, the file hashes to {live}")
    n = [r for r in rows if r[0] == "bytes"]
    if len(n) != 1 or len(n[0]) != 3 or n[0][1] != "harness/global/CLAUDE.md" or not n[0][2].isdigit():
        out.append(f"bad bytes row: {n}")
    elif int(n[0][2]) != pathlib.Path("harness/global/CLAUDE.md").stat().st_size:
        out.append("bytes row does not match the file's current size")

    two = {}
    for k in ("langpolicy", "globalhead", "reposhapebody", "todoline", "grokops", "herdrops", "units", "relations"):
        n = [r for r in rows if r[0] == k]
        if len(n) != 1 or len(n[0]) != 2:
            out.append(f"expected exactly one 2-field row for {k}, got {n}")
        else:
            two[k] = n[0][1]

    # 上の「基線を書く」block と同じ式で引き直す。1つでも違えば、書いた値が測った値ではない。
    g = pathlib.Path("harness/global/CLAUDE.md").read_text(encoding="utf-8").splitlines(keepends=True)
    s = next((i for i, l in enumerate(g) if l.startswith("## Language policy")), None)
    e = next((i for i in range(s + 1, len(g)) if g[i].startswith("## ")), None) if s is not None else None
    if s is None or e is None:
        out.append("harness/global/CLAUDE.md has no '## Language policy' section followed by another '## ' heading")
    else:
        if two.get("langpolicy") != h("".join(g[s:e]).encode()):
            out.append("langpolicy does not match the Language policy section as it stands now")
        if two.get("globalhead") != h("".join(g[:s]).encode()):
            out.append("globalhead does not match what stands above '## Language policy' as it is now")

    rs = "".join(pathlib.Path("skills/rika-chan/reference/repo-shape.md")
                 .read_text(encoding="utf-8").splitlines(keepends=True)[:88])
    for a, b in (("The four-role governance docs, README orientation, and secret discipline",
                  "The README orientation and secret discipline"),
                 ("- repo-docs: owns four-role governance, README/orientation content, and secret discipline.",
                  "- repo-docs: owns README/orientation content and secret discipline.")):
        if rs.count(a) != 1:
            out.append(f"repo-shape.md lines 1-88 contain {rs.count(a)} occurrences of {a[:50]!r}, expected 1")
        rs = rs.replace(a, b)
    if "four-role" in rs:
        out.append("repo-shape.md lines 1-88 still contain 'four-role' after the two planned replacements")
    if two.get("reposhapebody") != h(rs.encode()):
        out.append("reposhapebody does not match repo-shape.md lines 1-88 with the two planned replacements applied")

    if two.get("todoline") != h(TODO_LINE.encode()):
        out.append("todoline does not hash the line this plan names")

    def tree(d):
        acc = hashlib.sha256()
        for nm in listing(d):
            acc.update(nm.encode()); acc.update(b"\0")
            acc.update(pathlib.Path(nm).read_bytes()); acc.update(b"\0")
        return acc.hexdigest()
    for k, d in (("grokops", "skills/grok-ops"), ("herdrops", "skills/herdr-ops")):
        if two.get(k) != tree(d):
            out.append(f"{k} does not match {d} as it stands now")

    if two.get("units") != str(len(list(pathlib.Path("docs/decisions/units").glob("*.md")))):
        out.append("units is not the current count of docs/decisions/units/*.md")
    if two.get("relations") != str(len(list(pathlib.Path("docs/decisions/relations").glob("r-*.md")))):
        out.append("relations is not the current count of docs/decisions/relations/r-*.md")
    return out

@label("RECORDS-OK")
def _():
    import tomllib
    rec = pathlib.Path(RECS).read_text().splitlines()
    live = sorted(["units/" + q.name for q in pathlib.Path("docs/decisions/units").iterdir()]
                + ["relations/" + q.name for q in pathlib.Path("docs/decisions/relations").iterdir()]
                + ["skills/" + k for k in tomllib.loads(
                      pathlib.Path("registry.toml").read_text(encoding="utf-8"))["skills"]])
    out = []
    # 3種の prefix がそれぞれ1行以上あること(Acceptance)。数えるのは基線 file の側。
    pref = {"units/": 0, "relations/": 0, "skills/": 0}
    for l in rec:
        for k in pref:
            if l.startswith(k): pref[k] += 1; break
        else:
            out.append(f"records.txt has a row with none of the three prefixes: {l!r}")
    for k, c in pref.items():
        if c == 0: out.append(f"records.txt has no {k} row")
    if rec != live:
        only_file = [x for x in rec if x not in live]
        only_live = [x for x in live if x not in rec]
        out.append("baseline.records.txt is not the current listing"
                   + (f"; in the file but not live: {only_file[:5]}" if only_file else "")
                   + (f"; live but not in the file: {only_live[:5]}" if only_live else "")
                   + ("; same members, wrong order (it must be LC_ALL=C sorted)"
                      if not only_file and not only_live else ""))
    if "skills/doc-ops" in rec:
        out.append("baseline.records.txt already lists skills/doc-ops, so this is not a pre-work baseline")
    return out

@label("TODO-PLANTED")
def _():
    out = []
    # この file の見出しは `# Active` / `# Deferred` の単一 `#`(実測)。`## ` で探すと節が見つからない。
    text = pathlib.Path("docs/TODO.md").read_text(encoding="utf-8")
    todo = text.splitlines()
    a = next((i for i, l in enumerate(todo) if l.strip().lower() == "# active"), None)
    if a is None:
        return ["docs/TODO.md has no '# Active' heading, so 'in the Active section' cannot be judged"]
    b = next((i for i in range(a + 1, len(todo)) if todo[i].startswith("# ")), len(todo))
    if TODO_LINE not in todo[a:b]:
        where = "elsewhere in the file" if TODO_LINE in todo else "not in the file at all"
        out.append(f"the TODO line is {where}, not in the Active section (lines {a+1}..{b})")
    # 行が在ることだけでは足りない ── `CLEAN` は `docs/TODO.md` を丸ごと除外しているので、
    # 同じ commit で別の行を消しても、この Phase では誰も見ていない。手順は「1行足すだけ」
    # なので、HEAD からの差が**この1行の挿入ちょうど**であることまで見る。行末も込みで
    # 比べる(`keepends=True`)── 末尾の改行を落とす書き換えは、それが無いと diff に出ない。
    r = subprocess.run(["git", "show", "HEAD:docs/TODO.md"], capture_output=True, text=True)
    if r.returncode:
        out.append("docs/TODO.md is not readable at HEAD, so 'one line added, nothing else "
                   "touched' cannot be judged")
        return out
    was, now = r.stdout.splitlines(keepends=True), text.splitlines(keepends=True)
    ops = [o for o in difflib.SequenceMatcher(None, was, now).get_opcodes() if o[0] != "equal"]
    added = [l.rstrip("\n") for o in ops for l in now[o[3]:o[4]]]
    if any(o[0] != "insert" for o in ops):
        out.append("docs/TODO.md has lines that were changed or deleted since HEAD, not only "
                   f"added to; the line diff is {ops}")
    elif added != [TODO_LINE]:
        out.append(f"docs/TODO.md gained {added[:4]} since HEAD, expected exactly one added line, "
                   "this plan's TODO line")
    return out

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
PY
```
期待: exit 0 で、stdout が `CLEAN SELFTEST-1-OK SELFTEST-2-OK CHECK-OK BASELINE-OK RECORDS-OK TODO-PLANTED` の7語ちょうど。落ちた検査があれば stderr に `<label>: <理由>` が並び exit 1(手順1の `PRECONDITION-CLEAN` はこれとは別の、基線を書く**前**の1行)。この顔ぶれと順番は block 末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**Escalation**: 手順1が `PRECONDITION-CLEAN` を出さない ── この計画 file 以外に未 commit の path があり、owner が commit していない。止めて owner に返す(この Phase の唯一の停止条件)。`scripts/check.py` が基線で赤 ── 作業前から壊れているので、この計画の検算が意味を持たない。止めて owner に返す。

**When it does not work**: block の冒頭が `sys.version_info < (3, 11)` で止めたら、そこで**止めて owner に返す** ── Phase 0・1・4 の3つの検査が `registry.toml` を `tomllib` で読んでおり、検査ごとに迂回路を持たせる道は取れない(各 block の末尾が `reg == WANT` で検査の顔ぶれを見るので、1つだけ外部 command に差し替えると必ず赤になる)。実測: この機械の `python3` は 3.14.7。`git status --porcelain -z` を使うのは、この repo の git が `:!` pathspec magic を実装していないため(実測: `fatal: Unimplemented pathspec magic '_'`)── 除外は pathspec ではなく python 側の完全一致集合で行う。`git status --porcelain -z` が使えない git ならここに道は無い ── step 1 の block 冒頭が probe して exit 1 で止め、理由と git の message を出す。**行単位の parser に落とさない**: この読み方は step 1・`CLEAN`・Phase 5 の最終掃き出しの3箇所が共有していて、rename record の形が `-z`(`R  new\0old`)と行 mode(`R  old -> new`)で違うため、迂回路を作ると読み方が3箇所で割れる。実測: この機械の git は 2.50.1。(`tomllib` が無い python についてはここには道が無い ── この block は冒頭で止まっており、上に書いたとおり owner へ返す。)`scripts/check.py` が無ければ、`CHECK-OK` 自身が その4段(`scripts/check.py:16-19` の逐語 ── `render_harness.py --check`、`skillctl.py validate --all`、`check_decision_records.py`、`-m unittest discover -s tests`)を直接並べる。**散文の側で command を差し替えてはいけない**: block 末尾の `reg == WANT` が label の顔ぶれを見るので、`CHECK-OK` を外に出した時点で他が全部緑でも exit 1 になる ── だから迂回路は label の中に置いてある。実測: この repo に `scripts/check.py` は在り(837 byte)、4段はその `:16-19` と逐語で一致する。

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
   - Route each decision: why and what was chosen to decisions (unit form: `python3 scripts/new_decision.py unit`, one file per judgment, id from the clock); what is true now to STATUS, rewritten as a snapshot; what happens next to TODO, with completed lines moved out to decisions; a durable fact that causes an accident when forgotten to knowledge; the owner's standing will to rulings. Adopting repos only for the last two.
   - Bring current: STATUS older than the latest decision gets rewritten. A completed item still in TODO Active moves out. Surface a reverse orphan (a decision with no TODO line and no enacting code) rather than fixing it.
   - Run the walker once: `python3 <this-skill>/reference/check_six_roles.py <repo>`. Surface every finding; never delete an owner-authored line. Exit 1 or 2 is a stop, not an UNKNOWN.
   - - Mark the run: the skill's PostToolUse hook runs `scripts/mark_ran.py` on this run's first successful tool call; nothing to type here. ── **この1行は Phase 4 が、hook を置くのと同じ commit で足す。Phase 1 では書かない。** 文面が「走らせろ」ではなく「hook が走らせる」なのは、`mark_ran.py` が hook payload の JSON を stdin から読む script で、session 識別子の無い stdin では exit 2 だから ── 人(や model)が shell から裸で打つと必ず失敗する。marker を落とすのは常に hook で、この行はその機構を hot path 上で可視にするためだけに在る。Phase 4 が足すのはこの1行ちょうど ── 同じ行に他の command や註を書き足さない(`HOOKS-DECLARED` と `HOTPATH-MARK` が strip 一致で当てるので、書き足せば赤)。Phase 1 の `SKILLMD-OK` は上の4手を**逐語で**だけ要求し(見出し語だけの検査では中身の無い card が通る)、`Mark the run` が既に在れば赤にする。足されたことは Phase 4 の `HOTPATH-MARK` が見る。
4. `## Read next`
   - `reference/doc-sync.md`: the full pass ── staleness signatures, the compliance verdict, the fix-vs-surface confidence gate. Open it when the hot path is not enough.
   - `reference/six-role-rules.md`: the rule table the walker enforces, three kinds per role.
   - `reference/scaffold.md`: only when the repo has no records yet.
   - `reference/doc-governance-detail.md`: the unit form's field list, id shape, relation types, and the must-read-minimum state layer. Open it when writing a record, not to recall that records exist.

**Acceptance**: `skills/doc-ops/` に SKILL.md と reference/ の6 file が在り、移した4 file の sha256 が Phase 0 と一致し、抽出2 file が元の節の逐語+見出し1行であり、SKILL.md の frontmatter が `name` と `description` の2 key ちょうどで `description` が下に逐語で固定した1行であり、本文が `# doc-ops` **ちょうどの行**で始まって(`# doc-ops extra` も、見出しの上に書かれた散文も赤)`## Hot path` と `## Read next` を持ち、`# doc-ops` と `## Hot path` の間が下に逐語で固定した1段落とちょうど等しく、file 全体に ASCII の外の**字母**を持つ行が1つも無く(Language policy ── CJK だけを弾くと accent 付きの仏語も Cyrillic も通る。`—` `…` のような約物は弾かない)、`registry.toml` が HEAD の全文をそのまま先頭に残したまま、`[skills.doc-ops]` の block が**ちょうど1つ**、下に逐語で固定した4行の姿で足されている(他 skill の entry を書き換えたら赤 ── out_of_scope が名指す grok-ops・herdr-ops の行もこの file に在り、Phase 5 の hash は skill directory しか見ない)。**その後ろに別 session の `[skills.*]` block が続いていることは赤にしない** ── この計画の走行中に他の作業が skill を登録することは止められず、増えた**名前**を judge するのは Phase 4 の `SKILLS-DELTA-DOC-OPS` の持ち分で(`observed.md` の道と `git log -S` の裏取りつき)、Phase 1 でそれを赤にすると、他 session の commit ひとつでこの Phase が二度と緑にならない。`[skills.*]` でないもの(宙ぶらりんの注釈、別種の table)が足されていたら赤、`skillctl.py validate doc-ops` と新しい hooks key の test と `tests.test_skillctl` 全体が通る。

**Validation**: 検査は1つの python process にまとめる。shell の `&&` 連鎖は最後の command の exit code しか残さないので、前段が落ちても最後の検査が通れば block 全体が exit 0 になり、「label が1つ足りない」ことを人間が数える羽目になる(Phase 0 と同じ形)。

```bash
cd ~/harness/agent-harness
python3 - <<'PY'
import hashlib, pathlib, re, shutil, subprocess, sys, tempfile

def nonenglish(s):
    """英語でない**字**を返す。Language policy が英語と定める面の判定はこれ1本で行う。
    CJK だけを弾く検査だと、accent 付きの仏語も Cyrillic も英語として通る ──
    `feat(doc-ops): deplacer les regles` の e に accent を付けた形で実測済み。
    **決めないこと**: 「英語である」ことは決めない。上の例から accent を外した
    `feat(doc-ops): deplacer les regles` は ASCII の字母だけなので、この関数は空を返す。
    言語の判定は決定不能なので塞がない ── この repo で現に起きるのは日本語混入で、
    それはここで捕まる。Global Constraints の1つ目に同じ限界を書いてある。
    見るのは ASCII の外の**文字**で、`—` `…` `→` `·` のような約物は弾かない
    (実測: docs/decisions/ の33 file が非 ASCII 約物を持ち、そのうち字母まで持つのは
    日本語が残る旧 file だけ ── Language policy は forward-only なのでそれで正しい)。
    Latin 字母で書かれた非英語は機械では分けられない ── そこはこの検査の外。"""
    return sorted({c for c in s if ord(c) > 127 and c.isalpha()})

ok, bad, reg = [], [], []

def label(name):
    """検査1つを登録する decorator。例外も失敗として扱う。"""
    def wrap(fn):
        reg.append(name)
        try:
            msgs = fn() or []
        except Exception as exc:
            msgs = [f"{type(exc).__name__}: {exc}"]
        if msgs:
            bad.extend(f"{name}: {m}" for m in msgs)
        else:
            ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['BYTE-IDENTICAL-4', 'EXTRACTS-VERBATIM', 'SKILLMD-OK',
        'REGISTRY-OK', 'VALIDATE-OK', 'HOOKS-TEST-HOOKS',
        'HOOKS-TEST-UNEXPECTED', 'HOOKS-TEST-OTHER', 'SKILLCTL-TESTS-OK',
        'SELFTEST-1-OK', 'SELFTEST-2-OK']

BASE = "_dev/plan/doc-ops-skill.baseline.txt"

@label("BYTE-IDENTICAL-4")
def _():
    base = {}
    for line in pathlib.Path(BASE).read_text().splitlines():
        q = line.split()
        if len(q) == 3 and q[0] == "sha256":
            base[q[1]] = q[2]
    moved = {
      "skills/rika-chan/reference/check_six_roles.py": "skills/doc-ops/reference/check_six_roles.py",
      "skills/rika-chan/reference/list_six_role_targets.py": "skills/doc-ops/reference/list_six_role_targets.py",
      "skills/rika-chan/reference/doc-sync.md": "skills/doc-ops/reference/doc-sync.md",
      "harness/global/reference/doc-governance-detail.md": "skills/doc-ops/reference/doc-governance-detail.md",
    }
    out = []
    for old, new in moved.items():
        if old not in base:
            out.append(f"baseline has no sha256 row for {old}"); continue
        q = pathlib.Path(new)
        if not q.exists():
            out.append(f"{new} does not exist"); continue
        got = hashlib.sha256(q.read_bytes()).hexdigest()
        if base[old] != got:
            out.append(f"{new}: {got} != {base[old]}")
        if pathlib.Path(old).exists():
            out.append(f"{old} still exists")
    # 4 file の hash を当てるだけでは、**7 file 目**が見えない。Targets は
    # `skills/doc-ops/reference/` を6 file ちょうどと数えているのに、prefix で持つ限り
    # 余分な file は commit 検査も素通りする(`in_phase` は prefix 一致)。顔ぶれを当てる。
    # `rglob` で見るのは、入れ子の directory に置かれた file も6つの外だから。
    WANT_REF = {"doc-sync.md", "check_six_roles.py", "list_six_role_targets.py",
                "doc-governance-detail.md", "six-role-rules.md", "scaffold.md"}
    refdir = pathlib.Path("skills/doc-ops/reference")
    if not refdir.is_dir():
        out.append("skills/doc-ops/reference/ is not there")
    else:
        got = {q.relative_to(refdir).as_posix() for q in refdir.rglob("*") if q.is_file()}
        if got != WANT_REF:
            out.append(f"skills/doc-ops/reference/ holds {sorted(got)}, expected exactly "
                       f"{sorted(WANT_REF)} (missing {sorted(WANT_REF - got)}, "
                       f"unexpected {sorted(got - WANT_REF)})")
    return out

def section(text, heading):
    """`## X` 見出しの本文(次の `## ` 見出しの手前まで)。見出しが無ければ None。"""
    m = re.search(rf"(?m)^{re.escape(heading)}\s*$", text)
    if not m: return None
    rest = text[m.end():]
    n = re.search(r"(?m)^## ", rest)
    return rest[:n.start()] if n else rest

@label("EXTRACTS-VERBATIM")
def _():
    # 行番号を抽出と検査の両方に直書きすると、見出しがずれたときに「ずれた範囲で作り、
    # ずれた範囲と比べて」通ってしまう。境界は見出しから導き、計画が数えた範囲と
    # 一致することを併せて見る ── ずれていたら実測値を添えて赤にする。
    out = []
    for dst, src, hd, lo, hi, head in (
        ("skills/doc-ops/reference/six-role-rules.md", "skills/rika-chan/reference/repo-shape.md",
         "## Six-role detection", 89, 155, "# Six-role rules"),
        ("skills/doc-ops/reference/scaffold.md", "skills/rika-chan/reference/repo-docs.md",
         "## 1. Working-doc governance: scaffold the four roles "
         "(per global guidance; do not redefine them here)", 5, 13, "# Scaffolding the roles"),
    ):
        o, s = pathlib.Path(dst), pathlib.Path(src)
        if not o.exists(): out.append(f"{dst} missing"); continue
        if not s.exists(): out.append(f"{src} missing (Phase 2 must not run before this check)"); continue
        src_lines = s.read_text(encoding="utf-8").splitlines()
        # 行**ちょうど**で当てる。`startswith` だと `## Six-role detection extra` が
        # 節の頭として通り、逐語のはずの抽出が別の範囲を写したまま緑になる。
        starts = [i + 1 for i, l in enumerate(src_lines) if l.rstrip() == hd]
        if len(starts) != 1:
            out.append(f"{src}: {len(starts)} lines are exactly {hd!r}, expected exactly 1"); continue
        a = starts[0]
        b = next((i for i in range(a, len(src_lines)) if src_lines[i].startswith("## ")), len(src_lines))
        if (a, b) != (lo, hi):
            out.append(f"{src}: the section {hd!r} now spans {a}-{b}, but this plan extracts {lo}-{hi}; "
                       "the sed command above cut the wrong lines"); continue
        # 行末まで含めて比べる(`keepends=True`)。`splitlines()` だけで比べると、
        # 末尾の改行が在っても無くても同じ列になるので、改行を1 byte 落とした抽出が
        # 「逐語」として通る(実測: 2つの元 file はどちらも改行で終わり、それを削っても
        # `splitlines()` の結果は変わらない)。
        keep = s.read_text(encoding="utf-8").splitlines(keepends=True)
        got = o.read_text(encoding="utf-8").splitlines(keepends=True)
        want = [head + "\n"] + keep[a-1:b]
        if got != want:
            k = next((i+1 for i,(x,y) in enumerate(zip(got,want)) if x!=y), min(len(got),len(want))+1)
            same = [x.rstrip("\n") for x in got] == [x.rstrip("\n") for x in want]
            out.append(f"{dst} is not the verbatim slice {src}:{lo}-{hi} plus one heading "
                       f"(first difference at line {k}"
                       + (", and only in line endings -- a trailing newline was added or "
                          "dropped)" if same else ")"))
    return out

@label("SKILLMD-OK")
def _():
    out = []
    q = pathlib.Path("skills/doc-ops/SKILL.md")
    if not q.is_file():
        return ["skills/doc-ops/SKILL.md does not exist"]
    text = q.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return ["SKILL.md does not open with a --- frontmatter block"]
    fm = m.group(1).splitlines()
    keys = [l.split(":", 1)[0] for l in fm if re.match(r"^[A-Za-z0-9_-]+:", l)]
    if keys != ["name", "description"]:
        out.append(f"frontmatter top-level keys are {keys}, expected exactly ['name', 'description'] at this phase")
    if "name: doc-ops" not in fm:
        out.append("frontmatter has no exact line 'name: doc-ops'")
    # 行を**列挙**で当てる。`startswith("description:")` の1行だけを見ると、YAML では
    # その下に字下げした継続行を足して値を伸ばせる ── 継続行は `^[A-Za-z0-9_-]+:` に
    # 当たらないので `keys` は 2 個のまま、逐語比較も先頭行だけを見て通る(実測: 継続行を
    # 足した frontmatter で keys が `['name', 'description']`、先頭行一致が `True`)。
    # Acceptance は「`name` と `description` の2 key ちょうど」なので、空行を除いた
    # frontmatter が**その2行ちょうど**であることを見る。
    solid = [l for l in fm if l.strip()]
    d = next((l for l in fm if l.startswith("description:")), None)
    want = ("description: Read after a decision has been reached. Assigns the decision to one of "
            "the six governance roles (TODO / STATUS / decisions / archive / knowledge / rulings) "
            "and brings the repo's records current. Does not redefine the roles; reference/ holds "
            "their definitions.")
    if d is None:
        out.append("frontmatter has no description")
    elif d != want:
        out.append(f"description is not the line this plan fixes.\n  want: {want}\n  got : {d}")
    if solid and solid != ["name: doc-ops", want]:
        out.append("the frontmatter is not exactly the two lines this plan fixes (a continuation "
                   "line, a duplicate key or a comment would change what YAML reads while the "
                   f"key list and the first line still match): {[x[:70] for x in solid]}")
    body = text[m.end():]
    # 見出しは「その行ちょうど」で当てる。`startswith` だと `# doc-ops extra` が通り、
    # しかも下の冒頭段落の照合は `im` が None になって**黙って飛ぶ** ── 緩い検査が
    # 厳しい検査を無効にする経路なので、ここで落とす。
    # `\s*$` だと `# doc-ops   ` が通る ── Acceptance が言うのは「その行ちょうど」。
    im = re.search(r"(?m)^# doc-ops$", body)
    first = next((l for l in body.splitlines() if l.strip()), "")
    if im is None:
        out.append("the body has no line that is exactly '# doc-ops' (its first non-blank line is "
                   f"{first[:80]!r})")
    # `rstrip()` を噛ませると `# doc-ops   ` で始まる本文が通る ── 下の `im` は逐語で
    # 当てるので、もっと下に正しい見出しが在れば そちらを拾って黙る。比較は逐語で。
    elif first != "# doc-ops":
        # 「どこかに在る」では足りない。Acceptance は「本文が `# doc-ops` **ちょうどの行**で
        # 始まる」と言っているので、見出しの前に書かれた散文はここでしか落ちない。
        out.append("the body does not begin with '# doc-ops': something is written above it "
                   f"(the first non-blank line is {first[:80]!r})")
    # Global Constraints の Language policy は model-facing doc を英語と定めている。
    # 語だけを見る検査だと、見出しの下に日本語の散文を足しても通る。
    foreign = [(l.strip()[:80], nonenglish(l)) for l in text.splitlines() if nonenglish(l)]
    if foreign:
        out.append("SKILL.md carries non-English lines, which the Language policy forbids in a "
                   f"model-facing doc (line, the non-English letters in it): {foreign[:3]}")
    # 冒頭1段落。`# doc-ops` と `## Hot path` の間はこの3文**ちょうど** ── 「含む」で見ると
    # 後ろに何を書き足しても通り、Phase の Acceptance が言う「1段落」が検査されない。
    INTRO = ("Read this right after a decision has been reached. It assigns that decision to a "
             "role and brings the repo's records current. The role definitions are in "
             "`reference/`, not here.")
    hm = re.search(r"(?m)^## Hot path\s*$", body)
    # 飛ばさない。見出しが片方でも無い、順番が逆、のどれもここで名指す ── 条件が
    # 揃わなかったときに黙って通すと、冒頭段落は「書けば検査される」だけになる。
    if im is None or hm is None:
        out.append("the introductory paragraph cannot be checked because the body lacks an exact "
                   f"'# doc-ops' line ({im is not None}) or an exact '## Hot path' line ({hm is not None})")
    elif hm.start() <= im.end():
        out.append("'## Hot path' does not come after '# doc-ops', so there is no introductory "
                   "paragraph between them")
    else:
        span = body[im.end():hm.start()]
        # 空白を畳んでから比べるので、**段落の境目まで畳まれる** ── 空行で2段落に
        # 割った本文も `lead` としては一致する(実測: 割った文字列で一致が `True`)。
        # Acceptance は「1段落」と言っているので、畳む前に空行の有無を見る。
        if re.search(r"\n[ \t]*\n", span.strip("\n")):
            out.append("the text between '# doc-ops' and '## Hot path' is split by a blank line "
                       "into more than one paragraph; this plan fixes it as a single paragraph")
        lead = " ".join(span.split())
        if lead != " ".join(INTRO.split()):
            out.append(f"the text between '# doc-ops' and '## Hot path' is not the paragraph this "
                       f"plan fixes.\n  want: {INTRO}\n  got : {lead}")
    for h in ("## Hot path", "## Read next"):
        if not re.search(rf"(?m)^{re.escape(h)}\s*$", body):
            out.append(f"no {h!r} heading in the body")
    # 節を切り出してから探す。body 全体を探すと、4手が別の見出しの下に散っていても通る。
    hot = section(body, "## Hot path")
    if hot is None:
        out.append("cannot read the '## Hot path' section, so its steps cannot be judged")
    else:
        # hot path の4手を**逐語で**要求する。見出し語だけを探すと、その句を含む
        # 空の operator card が通る ── 手順の中身こそがこの skill の hot path。
        # 5手目 "Mark the run" は Phase 4 が hook と同じ commit で足す行なので、ここでは
        # 在ってはならない ── 足されたことは Phase 4 の HOTPATH-MARK が見る。
        def bulletlist(sec):
            """`- ` で始まる行から、次の `- ` か空行までを1つの箇条として畳んで返す。
            折り返した続きの行は同じ箇条に繋ぐ ── 見るのは箇条の**列**であって行ではない。"""
            items, cur = [], None
            for l in sec.splitlines():
                if l.lstrip().startswith("- "):
                    if cur is not None:
                        items.append(" ".join(cur.split()))
                    cur = l.lstrip()[2:]
                elif cur is not None:
                    if l.strip():
                        cur += " " + l
                    else:
                        items.append(" ".join(cur.split()))
                        cur = None
            if cur is not None:
                items.append(" ".join(cur.split()))
            return items
        STEPS = [
          "Read the repo, do not assume: which directory holds the records, whether the "
          "decisions ledger is prose or unit form (a freeze pointer naming a unit path), "
          "whether knowledge/rulings are adopted (a startup mechanism naming them; file "
          "presence is not adoption).",
          "Route each decision: why and what was chosen to decisions (unit form: "
          "`python3 scripts/new_decision.py unit`, one file per judgment, id from the clock); "
          "what is true now to STATUS, rewritten as a snapshot; what happens next to TODO, "
          "with completed lines moved out to decisions; a durable fact that causes an accident "
          "when forgotten to knowledge; the owner's standing will to rulings. Adopting repos "
          "only for the last two.",
          "Bring current: STATUS older than the latest decision gets rewritten. A completed "
          "item still in TODO Active moves out. Surface a reverse orphan (a decision with no "
          "TODO line and no enacting code) rather than fixing it.",
          "Run the walker once: `python3 <this-skill>/reference/check_six_roles.py <repo>`. "
          "Surface every finding; never delete an owner-authored line. Exit 1 or 2 is a stop, "
          "not an UNKNOWN.",
        ]
        # 節を**箇条の列**に畳んで、表と1対1で突き合わせる。空白の詰め方(改行での
        # 折り返し)は問わないが、語は1字も落とさない。
        # 「部分文字列として在るか」だけを見ると、順序を替えても、2度書いても、
        # 別の箇条を間に挟んでも緑になる。箇条の**数**を足しても足りない ── 偽の箇条を
        # 4本置き、本物の4手順を箇条ではない地の文に落とせば、数も部分文字列も揃う
        # (実測でその形が通った)。列として比べれば、そのどれも列の不一致で落ちる。
        want_steps = [" ".join(s.split()) for s in STEPS]
        got_steps = bulletlist(hot)
        for i in range(max(len(got_steps), len(want_steps))):
            g = got_steps[i] if i < len(got_steps) else "(no bullet here)"
            w = want_steps[i] if i < len(want_steps) else "(no step here)"
            if g != w:
                out.append(f"the Hot path's bullet {i + 1} is not the step this plan writes: "
                           f"has {g[:70]!r}, wants {w[:70]!r}")
        if "Mark the run" in hot:
            out.append("the Hot path already carries 'Mark the run', which this phase must not write "
                       "(Phase 4 adds it together with the hook that runs it)")
    # file 名が節の**どこかに**在るかだけでは、4つの案内を任意の散文に置き換えても
    # 緑になる。Hot path と同じく、箇条の列として逐語で突き合わせる。
    NEXT = [
      "`reference/doc-sync.md`: the full pass \u2500\u2500 staleness signatures, the compliance "
      "verdict, the fix-vs-surface confidence gate. Open it when the hot path is not enough.",
      "`reference/six-role-rules.md`: the rule table the walker enforces, three kinds per role.",
      "`reference/scaffold.md`: only when the repo has no records yet.",
      "`reference/doc-governance-detail.md`: the unit form's field list, id shape, relation "
      "types, and the must-read-minimum state layer. Open it when writing a record, not to "
      "recall that records exist.",
    ]
    nxt = section(body, "## Read next")
    if nxt is None:
        out.append("the body has no '## Read next' section")
    else:
        want_next = [" ".join(s.split()) for s in NEXT]
        got_next = bulletlist(nxt)
        for i in range(max(len(got_next), len(want_next))):
            g = got_next[i] if i < len(got_next) else "(no bullet here)"
            w = want_next[i] if i < len(want_next) else "(no entry here)"
            if g != w:
                out.append(f"the 'Read next' bullet {i + 1} is not the entry this plan writes: "
                           f"has {g[:70]!r}, wants {w[:70]!r}")
    return out

@label("REGISTRY-OK")
def _():
    # `tomllib` は python 3.11 から。Phase 0 の block 冒頭が走行の最初に版を確かめて
    # いるので、ここは無条件に読む ── 検査ごとに迂回路を持たせると、迂回した側が
    # 何を見ていないのかが検査ごとに散る。
    import tomllib
    data = tomllib.loads(pathlib.Path("registry.toml").read_text(encoding="utf-8"))
    row = data.get("skills", {}).get("doc-ops")
    if row is None: return ["registry.toml has no [skills.doc-ops]"]
    out = []
    if row.get("source") != "skills/doc-ops": out.append(f"source={row.get('source')!r}")
    if sorted(row.get("targets", [])) != ["claude", "codex"]: out.append(f"targets={row.get('targets')!r}")
    # doc-ops の行だけを見る検査では、同じ file の他 skill の block を書き換えても緑で通る
    # ── out_of_scope は grok-ops / herdr-ops を触らないと言っているのに、Phase 5 の hash は
    # skill directory しか見ないので、registry.toml の巻き添えはどの Phase からも見えない。
    # この Phase の編集は「末尾に1 block 足す」ちょうどなので、HEAD の全文が今の file の
    # **先頭にそのまま**残っていることを byte で見る(他 session が別 block を足していても
    # 先頭は動かないので、それは赤にならない ── 名前の差は Phase 4 が見る)。
    r = subprocess.run(["git", "show", "HEAD:registry.toml"], capture_output=True, text=True)
    if r.returncode:
        out.append("registry.toml is not readable at HEAD, so collateral edits to the other "
                   "skills' entries cannot be ruled out")
    else:
        now = pathlib.Path("registry.toml").read_text(encoding="utf-8")
        if not now.startswith(r.stdout):
            k = next((i for i, (x, y) in enumerate(zip(now, r.stdout)) if x != y),
                     min(len(now), len(r.stdout)))
            out.append("registry.toml is not HEAD with a block appended: it differs at byte "
                       f"{k} (got {now[k:k+60]!r}, HEAD has {r.stdout[k:k+60]!r}), so an entry "
                       "that was already there was edited or removed")
        else:
            # 「doc-ops を含む」では、余分な key を足した block も通る。Acceptance は
            # 「上で逐語に固定した1 block」と言っているので、その4行を逐語で当てる。
            # 末尾に別 session の block が続いていること自体は赤にしない ── 名前の差は
            # Phase 4 の SKILLS-DELTA-DOC-OPS が観測 file の道つきで judge する持ち分。
            want = ('[skills.doc-ops]\n'
                    'source = "skills/doc-ops"\n'
                    '# the six governance roles. claude writes them; the codex surface '
                    '(~/.agents/skills) reads the same rules.\n'
                    'targets = ["claude", "codex"]')
            # 「含む」で見ると、block に注釈や別 table を添えても通る ── Acceptance が
            # 言うのは「block が1つ足された姿」ちょうど。前後の空行だけを許す。
            suffix = now[len(r.stdout):]
            # 足された部分を table ごとに割ってから見る。丸ごと1つの文字列として
            # `want` と比べると、**別 session が同じ末尾に足した skill の block** まで
            # 「余分」として赤になる ── すぐ上の注記は、それを赤にしないと言っている
            # (名前の差は Phase 4 の持ち分)。実測: doc-ops の block の後ろに別 block を
            # 足した文字列で、丸ごとの比較は `False` を返した。
            # 別 session が足す block は、その table の**前**に注釈行を連れて来ることが
            # ある。`^(?=\[)` は `[` の行でしか割らないので、その注釈は手前の chunk の
            # 末尾に残る ── doc-ops の block に他人の注釈がくっついて、逐語比較が落ちる
            # (実測: 注釈を添えた suffix で `mineb == [want]` が `False`)。末尾の注釈の
            # 塊は後ろの table のものとして繰り上げ、比較は先頭の注釈を外した本体で行う。
            # 後ろに table が無い末尾の注釈だけはその場に残る ── doc-ops の block の
            # すぐ後ろに宙ぶらりんの注釈が足されたことは、下の `stray_t` が赤にする。
            def _tables(text):
                got, carry = [], []
                for chunk in re.split(r"(?m)^(?=\[)", text):
                    if not chunk.strip():
                        continue
                    lines = chunk.rstrip("\n").split("\n")
                    tail = []
                    while lines and (not lines[-1].strip()
                                     or lines[-1].lstrip().startswith("#")):
                        tail.insert(0, lines.pop())
                    got.append("\n".join(carry + lines).strip())
                    carry = tail
                if any(x.strip() for x in carry):
                    got.append("\n".join(carry).strip())
                return [x for x in got if x]

            def _body(chunk):
                """先頭の注釈・空行を外した本体。table の中ほどの注釈は残す ──
                doc-ops の block は3行目に注釈を持つので、落とすと `want` に当たらない。"""
                lines = chunk.split("\n")
                i = 0
                while i < len(lines) and (not lines[i].strip()
                                          or lines[i].lstrip().startswith("#")):
                    i += 1
                return "\n".join(lines[i:]).strip()

            tables = _tables(suffix)
            mineb = [_body(x) for x in tables if _body(x).startswith("[skills.doc-ops]")]
            if len(mineb) != 1 or mineb[0] != want:
                out.append("what was appended to registry.toml is not exactly the block this "
                           f"plan fixes.\n--- want ---\n{want}\n--- got ---\n{suffix[:400]}")
            stray_t = [x[:80] for x in tables if not _body(x).startswith("[skills.")]
            if stray_t:
                out.append("registry.toml gained something that is not a [skills.*] table: "
                           + "; ".join(stray_t[:3]))
            if set(row) != {"source", "targets"}:
                out.append(f"[skills.doc-ops] carries keys {sorted(row)}, expected exactly "
                           "['source', 'targets']")
    return out

def shell(name, cmd, want_stdout=None):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if r.returncode != 0:
            return [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]
        if want_stdout is not None and r.stdout.strip() != want_stdout:
            return [f"stdout was {r.stdout.strip()!r}, expected {want_stdout!r}"]
        return []

shell("VALIDATE-OK", "python3 scripts/skillctl.py validate doc-ops")
def mutant_survives(testname, old, new):
    """`scripts/` と `tests/` を写した tmpdir で、`skillctl.py` の1箇所を `old` → `new` に
    替えてから同じ test を走らせ、**落ちなければ**その旨を返す。test が緑であることだけを
    見る検査は、中身の空な test も無条件に通る test も緑にする ── この Phase が足す3件は
    どれも「こう書き換えたら赤くなる」という形の約束なので、書き換えた世界で1度走らせる。
    写しで走らせられるのは、`tests/test_skillctl.py` が `Path(__file__).parents[1] /
    "scripts" / "skillctl.py"` を読む作りだから(実測)── 写した tree の中で自足する。"""
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        shutil.copytree("scripts", root / "scripts")
        shutil.copytree("tests", root / "tests")
        f = root / "scripts" / "skillctl.py"
        s = f.read_text(encoding="utf-8")
        if s.count(old) != 1:
            return [f"the mutation anchor {old!r} occurs {s.count(old)} times in "
                    "scripts/skillctl.py, so this test could not be checked against a "
                    "skillctl.py with the change undone"]
        f.write_text(s.replace(old, new), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "unittest",
                            f"tests.test_skillctl.SkillctlTest.{testname}"],
                           capture_output=True, text=True, cwd=root)
        if r.returncode == 0:
            return [f"{testname} still passes against a skillctl.py where {old!r} became "
                    f"{new!r}, so it does not check the behaviour this phase adds -- an empty "
                    "test body, or one that asserts nothing, passes exactly like this"]
    return []

# 外部 validator が在る機械でしか意味を持たない test が1件ある(`skipUnless` を付ける
# と決めた3件目)。その条件をここでも同じ形で測り、無い機械では mutant を要求しない
# ── 走らなかった test は「落ちなかった」のではなく「何も言っていない」。
QV = pathlib.Path("~/.codex/skills/.system/skill-creator/scripts/quick_validate.py").expanduser()
HAVE_QV = QV.is_file() and pathlib.Path("/usr/bin/python3").is_file()

def hooks_test(label_name, testname, old, new, needs_qv=False):
    @label(label_name)
    def _():
        r = subprocess.run([sys.executable, "-m", "unittest",
                            f"tests.test_skillctl.SkillctlTest.{testname}"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            return [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]
        if needs_qv and not HAVE_QV:
            print(f"note: {testname} was not checked against a mutant because "
                  f"{QV} is not on this machine, which is also why the test itself skips",
                  file=sys.stderr)
            return []
        return mutant_survives(testname, old, new)

# 1件目は `hooks` を許可 tuple に足したこと自体を見る ── 足す前の tuple に戻せば赤。
hooks_test("HOOKS-TEST-HOOKS", "test_hooks_frontmatter_key_with_nested_block_passes",
           '    "hooks",\n', '')
# 2件目は握りつぶしが広がっていないことを見る ── 許可 tuple に `compatibility` を
# 足すと skillctl 自身も通し、`_only_unexpected_allowed_keys` が validator の苦情も
# 飲むので、demo が error に載らなくなる。そこで赤にならない test は何も見ていない。
hooks_test("HOOKS-TEST-UNEXPECTED", "test_unexpected_key_outside_the_allow_list_still_fails",
           '    "hooks",\n', '    "hooks",\n    "compatibility",\n')
# 3件目は「別の理由の苦情は今までどおり出る」ことを見る ── 握りつぶしを無条件に
# すれば赤になるはず。
# 変異させるのは**複製経路**そのもの。`_revalidate_without` が常に空を返す = 握りつぶす
# だけの実装に戻す、ということで、test の (b) が落ちなければ (b) は書かれていない。
hooks_test("HOOKS-TEST-OTHER", "test_other_skill_creator_complaints_still_surface",
           '    if not again.returncode:\n        return ""\n',
           '    return ""\n', needs_qv=True)
shell("SKILLCTL-TESTS-OK", "python3 -m unittest tests.test_skillctl")
shell("SELFTEST-1-OK", "python3 skills/doc-ops/reference/check_six_roles.py --self-test", "ok")
shell("SELFTEST-2-OK", "python3 skills/doc-ops/reference/list_six_role_targets.py --self-test", "ok")

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
PY
```
期待: exit 0 で、stdout が `BYTE-IDENTICAL-4 EXTRACTS-VERBATIM SKILLMD-OK REGISTRY-OK VALIDATE-OK HOOKS-TEST-HOOKS HOOKS-TEST-UNEXPECTED HOOKS-TEST-OTHER SKILLCTL-TESTS-OK SELFTEST-1-OK SELFTEST-2-OK` の11語ちょうど。1つでも落ちれば exit 1 で、stderr が `<label>: <理由>` の形で名指す。3件を suite 全体とは別に名指しで走らせるのは、test が存在しないときに `unittest` が「0件走って成功」ではなく `AttributeError` で非0を返すため ── 書き忘れがここで赤になる。さらに3件それぞれを、`skillctl.py` の当該箇所を**元に戻した写し**で1度ずつ走らせ、**赤になること**まで要求する ── 緑であることだけを見る検査は、中身の空な test も、何も assert しない test も緑にする。写しは `scripts/` と `tests/` を tmpdir に置いたもので、`tests/test_skillctl.py` が `Path(__file__).parents[1] / "scripts" / "skillctl.py"` を読む作りなので自足する(実測: 写しの中で既存の `test_allowed_frontmatter_keys_pass` が緑、`ALLOWED_FRONTMATTER_KEYS` から `"metadata",` の1行を落とすと赤)。戻し方は3件で違う ── 1件目は `"hooks",` を tuple から抜く、2件目は tuple に `"compatibility",` を足す(握りつぶしが広がった世界)、3件目は `if not _only_unexpected_allowed_keys(message):` を `if False:` にする(無条件に飲む世界)。3件目は外部 validator が在る機械でしか意味を持たないので、無い機械では mutant を要求せず stderr に1行残す(test 自身も同じ条件で skip される)。この顔ぶれと順番は block 末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**Escalation**: なし ── この Phase の commit はまだ無いので、戻し方は `git checkout -- <Targets の追跡済み path>` と `rm -rf skills/doc-ops`(Commit 節の規則)。

**When it does not work**: description の長さで落ちることは無い ── 上で逐語に固定した description は 246字で、`skillctl.py` の上限 1024字の4分の1以下(数えた)。もし長さ以外の理由で `validate doc-ops` が description を弾いたら、詰めるのではなく**止めて owner に返す**(可視条件: `validate doc-ops` が非0で、その message が `description` を名指す)── description は Global Constraints の「逐語で固定した文言」の1つで、直すには計画側の `want` も同時に変えることになり、計画が自分を検証できなくなる。弾いた message をそのまま添えて返す。`git mv` が index の衝突で落ちたら、`git mv -f` ではなく一度 `git status` を読み、Phase 0 の CLEAN が崩れていないか確かめてから再実行する。両 self-test は置き場所に依存しない(両 script とも sibling を import せず、`__file__` からの相対 path も引かない ── `grep -n '__file__\|^from \|^import '` で確認済み。`check_six_roles.py --self-test` は `tempfile.TemporaryDirectory()` の下に `git init` で repo を建てるので外部 command の `git` は要るが、それは PATH から引くもので script の位置とは無関係)ので、移設で落ちる経路は無い。落ちたら Phase 0 の sha256 と突き合わせ、編集が混入していないか見る。`tomllib` が無い python(3.11 未満)なら、この Phase に来る前に Phase 0 の block 冒頭が exit 1 で止めている(そこに理由と現在の版が出る)── だからここでは何も差し替えず、`import tomllib` をそのまま読む。この検査だけを外部 command に置き換える道は取れない: block は1本の heredoc で、末尾が `reg == WANT` で**登録された検査の顔ぶれ**を見るので、`REGISTRY-OK` を抜けば他が全部緑でも exit 1 になる。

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
cd ~/harness/agent-harness
python3 - <<'PY'
import difflib, hashlib, pathlib, re, subprocess, sys

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]
ok, bad, reg = [], [], []

def label(name):
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['RIKA-CLEAN', 'REPOSHAPE-EXACT', 'STEPS-RENUMBERED',
        'CODE-UNCHANGED', 'NO-COLLATERAL', 'VALIDATE-OK',
        'TESTS-OK']

@label("RIKA-CLEAN")
def _():
    # 語彙は Global Constraints が数え上げたものと同じ。変えたのは当たり方だけ ──
    # 大小を問わず(`SIX-ROLE`)、区切りは1つ以上の `-` か空白(`Six Role`、`six  role`)。
    # `.` を escape しない `[Ss]ix.role` は `sixXrole` にも当たっていた(実測)。
    # `governance` を挟む形(`four governance roles`)はここでは拾わない ── それは
    # tree の形と owner 裁定の語彙で、frame が rika-chan に残すと決めた側(下の境界の節)。
    pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                     r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    # 名指しの除外は行番号ではなく逐語(行番号はこの Phase の編集で動く)。
    # owner 自身が書いた裁定行。文言を書き換えるのは owner の言葉を書き換えること。
    RUL = "skills/rika-chan/reference/repo-rulings.md"
    allow = [
        (RUL, "Renaming the four-role directories to `docs/` is explicitly refused by this repository."),
    ]
    out = []
    # 裁定行がもう1行出てきたときの道。計画 file は走行中に書き換えられないので、例外は
    # 観測 file の1行で足す ── 足した事実が必ず file に残る。足せるのは repo-rulings.md
    # の行だけで、しかも下で HEAD の行と逐語照合されるので、任意の行は通らない。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    added_rulings = []
    for mo in re.finditer(r"(?m)^phase 2: owner ruling kept at (.+?) :: (.+)$",
                          obsp.read_text(encoding="utf-8") if obsp.is_file() else ""):
        if mo.group(1) != RUL:
            out.append(f"observed.md keeps an owner ruling at {mo.group(1)}; only {RUL} may carry one")
        else:
            added_rulings.append(mo.group(2).strip())
    # 足せるのは **1行だけ**。計画は「裁定行が**もう1行**出てきた場合に限り、4つ目の除外を
    # 足せる」と書いている(Acceptance も除外を3つと数えている)。何行でも足せる形にすると、
    # `repo-rulings.md` に6役語彙を持つ行が何行も在る repo では、その全部を除外へ回せる
    # ── 逐語照合は「その文言が HEAD に在る」ことしか言わないので、行数の歯止めにならない。
    if len(added_rulings) > 1:
        out.append(f"observed.md adds {len(added_rulings)} owner-ruling exclusions, but this plan "
                   "counts three exclusions and allows exactly one more: "
                   f"{[x[:60] for x in added_rulings[:3]]}. Two or more is a situation the plan "
                   "did not count -- stop and take it to the owner instead of widening the "
                   "exclusion list during the run")
    else:
        allow += [(RUL, x) for x in added_rulings]
    # 許すのは文言だが、その文言が載っている**行が HEAD のまま**であることまで見る。
    # 部分文字列で許すだけだと、同じ行の残り(`Do not propose it.`)を消しても緑になり、
    # Acceptance の「owner の行を逐語で残す」が誰にも検査されない。
    head_lines = {}
    for ap in {a[0] for a in allow}:
        rh = subprocess.run(["git", "show", f"HEAD:{ap}"], capture_output=True, text=True)
        head_lines[ap] = None if rh.returncode else set(rh.stdout.splitlines())
        if head_lines[ap] is None:
            out.append(f"{ap} is not readable at HEAD, so its owner-authored lines cannot be held fixed")
    seen = set()
    for q in sorted(pathlib.Path("skills/rika-chan").rglob("*")):
        if not q.is_file(): continue
        s = q.as_posix()
        if "/__pycache__/" in s or s.startswith("skills/rika-chan/_dev/"): continue
        # 拡張子で絞らない ── Acceptance は「生きた面に残さない」と言っている。
        # 実測: この面には `.yaml` も在る(`skills/rika-chan/agents/openai.yaml`)。
        # binary は下の decode で落ちる。
        try: text = q.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        for i, line in enumerate(text.splitlines(), 1):
            if not pat.search(line): continue
            rest = line
            for a in allow:
                if a[0] == s and a[1] in rest:
                    seen.add(a)
                    hl = head_lines.get(a[0])
                    if hl is not None and line not in hl:
                        out.append(f"{s}:{i}: the allow-listed owner ruling sits on a line that is "
                                   f"not HEAD's line verbatim: {line.strip()[:120]}")
                    # 許すのは「その文言」であって「その行」ではない。許した部分を取り除いた
                    # 残りをもう一度かける ── 同じ行に禁止語を書き足す抜け道を塞ぐ。
                    rest = rest.replace(a[1], "")
            if pat.search(rest):
                out.append(f"{s}:{i}: {line.strip()[:120]}")
    for a in allow:
        if a not in seen:
            out.append(f"allow-listed line no longer present, so the exception is stale: {a[0]} :: {a[1][:60]}")
    return out

@label("REPOSHAPE-EXACT")
def _():
    want = None
    for line in pathlib.Path("_dev/plan/doc-ops-skill.baseline.txt").read_text().splitlines():
        q = line.split()
        if len(q) == 2 and q[0] == "reposhapebody": want = q[1]
    if want is None: return ["baseline has no reposhapebody row"]
    got = hashlib.sha256(pathlib.Path("skills/rika-chan/reference/repo-shape.md").read_bytes()).hexdigest()
    return [] if got == want else [f"repo-shape.md {got} != baseline {want}"]

@label("STEPS-RENUMBERED")
def _():
    # 番号を数えるのは**走行 step の節**だけ。file 全体を走査すると、別の節に番号付きの
    # 箇条が1つ在るだけで、正しく振り直した走行列が赤になる ── 節の外の番号はこの
    # Phase の持ち分ではない。節は `## 走行` の行から次の `## ` の行まで。
    text = pathlib.Path("skills/rika-chan/SKILL.md").read_text(encoding="utf-8")
    # 見出し行の残りを `.*` で取ると、`re.S` が効いているので改行まで飲み、節が
    # 空になる(実測: 走行列が `[]` になった)。行末までは `[^\n]*` で止める。
    sec = re.search(r"(?m)^## 走行[^\n]*\n(.*?)(?=^## |\Z)", text, re.S)
    if sec is None:
        return ["skills/rika-chan/SKILL.md has no '## 走行' heading, so the run steps cannot "
                "be located (this Phase renumbers that section and nothing else)"]
    steps = [m.group(1) for m in re.finditer(r'(?m)^(\d+(?:\.\d+)?)\. ', sec.group(1))]
    want = ["0", "0.5", "1", "2", "3", "4", "5", "6", "7", "8"]
    return [] if steps == want else [f"steps {steps} != {want}"]

@label("CODE-UNCHANGED")
def _():
    # Global Constraints は「動作するコードは変えない、comment と docstring の1行書き換えだけ」
    # と言っている。語彙走査と test ではそれを見ていない ── test が通る code 変更は通る。
    # comment は AST に載らないので、docstring を落とした AST を before/after で比べれば、
    # 「comment と docstring しか変わっていない」がそのまま判定になる。**何に**書き換えた
    # かはこの検査からは見えない ── そちらは NO-COLLATERAL が FRAG の逐語で固定する。
    # 二重に見えるが向きが逆で、ここは code、あちらは散文を押さえている。
    import ast

    def skeleton(src, where):
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                b = node.body
                if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                   and isinstance(b[0].value.value, str):
                    node.body = b[1:] or [ast.Pass()]
        return ast.dump(ast.fix_missing_locations(tree))

    out = []
    for q in ("skills/rika-chan/reference/detector_rules.py",
              "skills/rika-chan/reference/fleet_survey.py",
              "skills/rika-chan/reference/shape_gate.py"):
        r = subprocess.run(["git", "show", f"HEAD:{q}"], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{q}: cannot read it at HEAD ({r.stderr.strip()[:120]})"); continue
        try:
            was = skeleton(r.stdout, q)
            now = skeleton(pathlib.Path(q).read_text(encoding="utf-8"), q)
        except SyntaxError as exc:
            out.append(f"{q}: does not parse ({exc})"); continue
        if was != now:
            out.append(f"{q}: the code changed, not only comments and docstrings "
                       "(the docstring-stripped AST differs from HEAD)")
    return out

# この Phase が触る file の、逐語で名指した置換。(path, old, new, 件数)
# 下の NO-COLLATERAL だけが読む。件数はすべて1で、実測したのは **Phase 0 の
# precondition が commit させる作業 tree** ── `NO-COLLATERAL` はそれを `HEAD:` から
# 読むので、両者が同じであることは `PRECONDITION-CLEAN` が保証している。
# (計画を書いた時点では `repo-docs.md` が未追跡で、`SKILL.md` の2行も未 commit だった
#  ── どれも owner が先に commit する側。`git show HEAD:` で測ると 0 件に見える。)
R = "skills/rika-chan/reference/"
SK = "skills/rika-chan/SKILL.md"
FRAG = [
    (R + "supersession.md",
     "Four-role ledger currency (STATUS/TODO/decisions staleness) is the doc-sync pass, "
     "run just before this one; do not re-author ledgers here.",
     "Ledger currency is the doc-ops skill's pass, not this one; do not re-author ledgers here.", 1),
    (R + "supersession.md", "two masks from doc-sync still hold here:",
     "two masks from that pass still hold here:", 1),
    (R + "supersession.md", "Four-role ledgers (STATUS/TODO) stay doc-sync's.",
     "Ledgers stay the doc-ops skill's.", 1),
    (R + "verification.md",
     "The writing that invites the wrong resolution is a real finding for doc-sync; the absence is not.",
     "The writing that invites the wrong resolution is a real finding; the absence is not.", 1),
    (R + "detectors.md", "doc-sync の準拠判定と skill-shape の ship gate が両方ここを参照する",
     "記録パスの判定と skill-shape の ship gate が両方ここを参照する", 1),
    (R + "detectors.md", "doc-sync's compliance verdict and skill-shape's ship gate both apply this list",
     "The records pass's compliance verdict and skill-shape's ship gate both apply this list", 1),
    (R + "detectors.md", "four-role docs", "governance docs", 1),
    (R + "detect.sh", "doc-sync の準拠判定 / skill-shape の ship gate が",
     "記録パスの判定 / skill-shape の ship gate が", 1),
    (R + "repo-docs.md",
     "Two responsibilities, both method-not-boilerplate: (1) maintain working-doc governance, "
     "(2) maintain orientation and secret discipline.",
     "One responsibility, method-not-boilerplate: maintain orientation and secret discipline.", 1),
    (R + "repo-docs.md", "## 2. Orientation map + .gitignore", "## Orientation map + .gitignore", 1),
    (R + "repo-docs.md", "repo の四役 doc・", "", 1),
    (SK, "Six-role detection already ran: a blocked 0.5 still returns those lines. "
         "Six-role exit 1 or 2 is BLOCKED for the whole run and does not name DONE.", "", 1),
    (SK, "Six-role detection is the exception: exit 1 or 2 is BLOCKED for the whole run.", "", 1),
    (SK, "repo-docs パス(reference/repo-docs.md): 四役 doc・README/orientation map を整備する。",
         "repo-docs パス(reference/repo-docs.md): README/orientation map を整備する。", 1),
    (SK, "中心=掃除3パスと doc-sync が読む対象", "中心=掃除3パスが読む対象", 1),
    (SK, "(後発 doc-sync が先発の台帳を上書きして項目を落とす)",
         "(後発の走行が先発の記録を上書きして項目を落とす)", 1),
    (SK, "検索半径=参照追従の grep と四役台帳の照合が見る範囲",
         "検索半径=参照追従の grep が見る範囲", 1),
    (SK, "README と四役 doc・build/依存", "README・build/依存", 1),
    # .py の3 file。RIKA-CLEAN の語彙走査はここを「消せ」としか言わず、CODE-UNCHANGED は
    # comment と docstring を**落としてから**比べるので、この3 file の comment は何をどう
    # 書き換えても誰も見ていなかった。他の散文 file と同じく逐語で固定する。
    (R + "detector_rules.py", "# deliberate audit (`detect.sh`, a doc-sync pass) still runs it.",
     "# deliberate audit (`detect.sh`, a records pass) still runs it.", 1),
    (R + "fleet_survey.py", "The one directory holding the four roles, whose name is the repo's own.",
     "The one directory holding the governance records, whose name is the repo's own.", 1),
    (R + "shape_gate.py", "ordinary orientation docs, the four-role ledgers, and",
     "ordinary orientation docs, the governance ledgers, and", 1),
    # `check_repo` の docstring は段落ごと。末尾の行き先だけを替えると6役の列挙が
    # 残り、outcome が言う「rika-chan に6役の記述を残さない」が果たされない
    # (`RIKA-CLEAN` の語彙は `governance` を挟む形を拾わないので、そこも素通りする)。
    (R + "shape_gate.py",
     "    The six governance roles (TODO / STATUS / decisions / archive / knowledge /\n"
     "    rulings) belong to check_six_roles.py. Restating one of their rules here\n"
     "    would put the same rule in two places, which is the drift this pass exists\n"
     "    to catch.\n",
     "    The governance-record rules belong to the doc-ops skill. Restating one of\n"
     "    them here would put the same rule in two places, which is the drift this\n"
     "    pass exists to catch.\n", 1),
]

@label("NO-COLLATERAL")
def _():
    # RIKA-CLEAN は「6役の語が消えたか」しか見ない。6役と無関係な規則をこの Phase で
    # 書き直しても、その検査は緑のまま通る ── out_of_scope は「置き場所を動かすだけ」。
    # なので、書き換わった file が **HEAD にこの計画が名指した編集を当てたもの**で
    # あることを直接見る。repo-shape.md だけは REPOSHAPE-EXACT が sha256 で固定して
    # いるのでここでは扱わない。3つの .py はここで扱う ── CODE-UNCHANGED は comment と
    # docstring を落としてから比べるので、まさにこの Phase が書き換える面を見ていない。
    out = []

    def head(path):
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        return None if r.returncode else r.stdout

    def apply(path, want):
        for q, old, new, n in FRAG:
            if q != path: continue
            if want.count(old) != n:
                out.append(f"{path} at HEAD: {want.count(old)} occurrences of {old[:50]!r}, "
                           f"this plan says {n}")
            want = want.replace(old, new)
        return want

    def same(path, want):
        got = pathlib.Path(path).read_text(encoding="utf-8")
        if got == want: return
        k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
        out.append(f"{path} is not HEAD with exactly the named edits applied "
                   f"(first difference at byte {k}: got {got[k:k+60]!r} want {want[k:k+60]!r})")

    # 1. 置換しか入らない file は byte 単位で固定できる(.py の3 file もここ ──
    #    この Phase の編集は comment と docstring の置換だけなので同じ形で固定できる)。
    for path in (R + "supersession.md", R + "verification.md", R + "detectors.md", R + "detect.sh",
                 R + "detector_rules.py", R + "fleet_survey.py", R + "shape_gate.py"):
        was = head(path)
        if was is None: out.append(f"{path}: not readable at HEAD"); continue
        same(path, apply(path, was))

    # 2. repo-docs.md は節が1つ落ちる。範囲は行番号ではなく見出しから導く。
    path = R + "repo-docs.md"
    was = head(path)
    if was is None:
        out.append(f"{path}: not readable at HEAD")
    else:
        wl = was.splitlines(True)
        a = [i for i, l in enumerate(wl) if l.startswith("## 1. Working-doc governance:")]
        b = [i for i, l in enumerate(wl) if l.startswith("## 2. Orientation map")]
        if len(a) != 1 or len(b) != 1 or a[0] >= b[0]:
            out.append(f"{path} at HEAD: expected one '## 1. Working-doc governance:' line above "
                       f"one '## 2. Orientation map' line, found {len(a)} and {len(b)}")
        else:
            same(path, apply(path, "".join(wl[:a[0]] + wl[b[0]:])))

    # 2b. 表にも `phase 2: added` にも無い file が、この面で動いていないこと。表の path を
    #     回るだけでは、回復手順で足した file が**そのあと何をされても**緑になる ── 消しても、
    #     丸ごと書き換えても、表に無いので誰も読まない。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
    # label は綴りまで当てる。`RIKA-CLEAN` はこの Phase の「When it does not work」が
    # 名指した唯一の見つけ方で、`(found by ANYTHING)` を免除として読んではいけない。
    # path も範囲で閉じる: `RIKA-CLEAN` が走査するのは `skills/rika-chan/` だけなので、
    # その外を名指した行は「`RIKA-CLEAN` が出した」と書いてあること自体が偽 ── この
    # Phase の Targets も Acceptance も rika-chan の面しか持たない。
    extra = {m.group(1) for m in re.finditer(
        r"(?m)^phase 2: added (.+) \(found by RIKA-CLEAN\)$", obst)
        if m.group(1).startswith("skills/rika-chan/")}
    known = {q for q, *_ in FRAG} | {SK, R + "repo-shape.md"} | extra
    moved = set(zsplit(subprocess.run(
        ["git", "diff", "-z", "--name-only", "HEAD", "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    moved |= set(zsplit(subprocess.run(
        ["git", "ls-files", "-z", "--others", "--exclude-standard",
         "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    stray = sorted(q for q in moved
                   if q not in known and not q.startswith("skills/rika-chan/_dev/"))
    if stray:
        out.append(f"files under skills/rika-chan changed that this plan does not name: {stray}. "
                   "If RIKA-CLEAN found one, write \"phase 2: added <path> (found by RIKA-CLEAN)\" "
                   "as its own line in _dev/plan/doc-ops-skill.observed.md and commit it with the file")
    V2 = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                    r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    for q in sorted(extra):
        if not pathlib.Path(q).is_file():
            out.append(f"observed.md says {q} was edited under this phase's recovery path, but the "
                       "file is not there now -- that path removes the six-role passage, not the file")
            continue
        # 在るだけでは足りない。回復手順が許すのは「6役の語を持つ行を直す」ことなので、
        # HEAD 側で語を持たなかった行が動いていたら、それはこの Phase の持ち分を越えている。
        was = head(q)
        if was is None:
            out.append(f"{q}: not readable at HEAD. Phase 0 の `PRECONDITION-CLEAN` が通って "
                       "いる以上、走行開始時に未追跡 file は1つも無かったので、この file は "
                       "走行中に生まれたものであって回復経路の対象ではない ── 計画の穴。"
                       "止めて owner に返す")
            continue
        wl2 = was.splitlines()
        ops2 = [o for o in difflib.SequenceMatcher(
            None, wl2, pathlib.Path(q).read_text(encoding="utf-8").splitlines()).get_opcodes()
            if o[0] != "equal"]
        untouched = [wl2[i] for o in ops2 for i in range(o[1], o[2]) if not V2.search(wl2[i])]
        if untouched:
            out.append(f"{q}: the recovery path may only rewrite lines that carry six-role "
                       "vocabulary, but these HEAD lines were changed or removed as well: "
                       f"{[l.strip()[:70] for l in untouched[:5]]}")
        # HEAD 側だけを見ても、語を持つ行を**別の指示に差し替える**のは止まらない
        # ── 新しい行が語を持たなければ `RIKA-CLEAN` も黙る。免除 commit と同じ手で、
        # 置換は observed.md に前後を逐語で書かせ、その対だけを許す。
        nl2 = pathlib.Path(q).read_text(encoding="utf-8").splitlines()
        recorded = {(a, b) for f, a, b in re.findall(
            r"(?m)^phase 2: (.+?) :: (.+) :: (.+)$", obst) if f == q}
        for o in ops2:
            if o[0] == "insert":
                out.append(f"{q}: the recovery path removes a six-role passage; it may not add "
                           f"lines, but it added {[l.strip()[:70] for l in nl2[o[3]:o[4]]][:3]}")
            elif o[0] == "replace":
                olds, news = wl2[o[1]:o[2]], nl2[o[3]:o[4]]
                if len(olds) != len(news):
                    out.append(f"{q}: a recovery rewrite turned {len(olds)} lines into "
                               f"{len(news)}; rewrite line for line so each one can be recorded")
                    continue
                for a, b in zip(olds, news):
                    # 記録の欄は `a.strip()` / `b.strip()` なので、記録は**本文**の
                    # 書き換えしか授権できない。両側を strip して当てるだけだと、
                    # 同じ本文を別の字下げで書き直した行まで「記録済み」になる ──
                    # markdown でも YAML でも字下げは意味(入れ子・code block)を
                    # 持つので、本文が同じでも別の文書になりうる。だから記録は
                    # 本文についてだけ効かせ、字下げは変えていないことを別に見る。
                    ind = lambda s: s[:len(s) - len(s.lstrip())]
                    if ind(a) != ind(b):
                        out.append(f"{q}: a recovery rewrite changed a line's indentation "
                                   f"({ind(a)!r} -> {ind(b)!r}); the record form only carries the "
                                   "stripped text, so it cannot authorise a re-indent. Keep the "
                                   "indentation and rewrite the text only")
                        continue
                    if (a.strip(), b.strip()) not in recorded:
                        out.append(f"{q}: this line was rewritten without a record. Write "
                                   f"\"phase 2: {q} :: {a.strip()} :: {b.strip()}\" as its own "
                                   "line in _dev/plan/doc-ops-skill.observed.md and commit it "
                                   "with the file")

    # 3. SKILL.md は行の削除と番号の繰り上げが入るので byte では固定しない。
    #    「今在る行は HEAD の行から、この計画が許した書き換えだけで導けるか」と
    #    「消えた行は6役の語を持つか」の2方向で見る。空白の詰め方は問わない。
    was = head(SK)
    if was is None:
        out.append(f"{SK}: not readable at HEAD")
    else:
        VOCAB = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                           r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
        STEP = re.compile(r"^(\d)\. ")
        subs = [(o, n) for q, o, n, _ in FRAG if q == SK]
        norm = lambda l: " ".join(l.split())

        def derived(l):
            """HEAD の1行から、この計画が許した書き換えだけで到達できる行(正規化済み)。"""
            acc = {l}
            for o, n in subs:
                acc |= {x.replace(o, n) for x in acc if o in x}
            for x in list(acc):
                m = STEP.match(x)
                if m and m.group(1) != "0":
                    acc.add(f"{int(m.group(1)) - 1}. " + x[3:])
            return {norm(x) for x in acc}

        wl = was.splitlines()
        gl = pathlib.Path(SK).read_text(encoding="utf-8").splitlines()
        allowed = set().union(*(derived(l) for l in wl)) if wl else set()
        nowset = {norm(l) for l in gl}
        added = [l for l in gl if l.strip() and norm(l) not in allowed]
        if added:
            out.append(f"{SK} carries lines that are neither a HEAD line, nor one of this plan's "
                       f"named substitutions, nor a step line renumbered down by one: {added[:5]}")
        stray = [l for l in wl if l.strip() and not (derived(l) & nowset) and not VOCAB.search(l)]
        if stray:
            out.append(f"{SK} lost lines that carry none of the six-role vocabulary, so removing "
                       f"them is not part of this move: {stray[:5]}")
        # 上の2つは集合で見ている ── 集合は**並べ替え**と**重複**を見逃す。HEAD の段落を
        # 入れ替えても、HEAD の1行を2箇所に複製しても、どちらも緑で通ってしまう。
        # HEAD で1度しか現れない行だけを順に辿って見る(重複行はどの1本に対応するか
        # 決まらないので順番の証拠にならない。HEAD の重複は ``` と --- の2種だけ ── 実測)。
        cur = [norm(l) for l in gl if l.strip()]
        uniq = [l for l in wl if l.strip() and sum(1 for x in wl if norm(x) == norm(l)) == 1]
        i, misorder = 0, []
        for l in uniq:
            d = derived(l)
            cand = [k for k, v in enumerate(cur) if v in d]
            if not cand:
                continue                      # 消えた行 ── 直前の stray が見ている
            if len(cand) > 1:
                out.append(f"{SK}: the HEAD line {l.strip()[:80]!r} occurs once at HEAD but "
                           f"{len(cand)} times now, so a line was duplicated")
            elif cand[0] < i:
                misorder.append(l.strip()[:80])
            else:
                i = cand[0]
        if misorder:
            out.append(f"{SK}: lines that survive the move no longer appear in HEAD's order, so "
                       f"the file was reordered as well as cut: {misorder[:5]}")
    return out

def shell(name, cmd):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]

shell("VALIDATE-OK", "python3 scripts/skillctl.py validate rika-chan")
shell("TESTS-OK", "python3 -m unittest discover -s tests")

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
PY
```
期待: exit 0 で、stdout が `RIKA-CLEAN REPOSHAPE-EXACT STEPS-RENUMBERED CODE-UNCHANGED NO-COLLATERAL VALIDATE-OK TESTS-OK` の7語ちょうど。`CODE-UNCHANGED` は3つの `.py` を HEAD の姿と比べる ── docstring を落とした AST が一致することを見るので、comment の書き換えは通り、code の書き換えは(test が通っても)赤になる。`TESTS-OK` は `shape_gate.py` と `fleet_survey.py` に手が入るために足してある ── docstring しか触らないという主張を、この repo のテストで裏を取る。`RIKA-CLEAN` が落ちれば、stderr が残った行を `path:行番号: 本文` で全部名指す。`skills/rika-chan/_dev/` は凍結された自前の台帳なので走査から外す(append-only、書き換えない ── Global Constraints の例外(2))。この顔ぶれと順番は block 末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**この検査が見ているもの、見ていないもの。** pattern が拾うのは**6役 pass の語彙**(`6役` `四役` `six-role` `four-role` `doc-sync` `準拠判定` `check_six_roles` `list_six_role_targets`)で、役の名前そのもの(`TODO` `STATUS` `decisions` `archive` `knowledge` `rulings`)は拾わない。これは意図した境界で、frame がそう定めている:

- constraint「reposhape は tree の形の仕事として rikachan に残る」── `repo-shape.md:41` の `exactly one governance dir holding \`STATUS.md\` / \`TODO.md\` / \`decisions/\` / \`archive/\`` は tree 形の schema そのもので、残る側。`shape_gate.py:177` の `OWNED_NAMES = frozenset({"README.md", "SKILL.md", "STATUS.md", "TODO.md"})` と `fleet_survey.py:147-148` の存在検知も同じ(file 名として役名を使っている)。
- out_of_scope「6役の中身の作り直しもしない ── 置き場所を動かすだけ」── `supersession.md:15` の `A decisions entry is never a deletion target: the ledger is append-only`、`skill-shape.md:27` の `it lives in decisions/architecture, never in a runtime doc`、rika-chan 自身の8番 step が owner 裁定を `reference/repo-rulings.md` へ流す規則は、どれも rika-chan 自身の仕事の規則で、6役 governance の定義ではない。

Phase 1 と Phase 2 を当てたあとに rika-chan の生きた面へ残る役名の言及は**実測で46行**(Phase 1 が `doc-sync.md` / `check_six_roles.py` / `list_six_role_targets.py` を持ち出したあとの数)、その全部が上の2類のどちらか ── file 名・directory 名としての用法か、rika-chan 自身の台帳規則。役名まで禁止語にすると reposhape の schema と rika-chan 自身の記録規則が壊れ、frame の constraint と out_of_scope の両方に反する。

`repo-rulings.md:17` を除外するのも同じ境界の帰結であって、その行だけの特例ではない ── 同じ file の `:23`(TODO/STATUS の bold は owner の prose)、`:39`(TODO の rationale 規則と global の食い違い)、`:41`(P1 in the TODO)も owner の裁定で、いずれも役名を**名前として**使っている。`:17` だけが禁止語(`four-role`)を含むのは、その裁定が「四役 directory」という**名前**について述べているからで、rika-chan が6役 governance を実行しているからではない。owner が自分の言葉で書いた standing will なので、文言は変えない。Phase 5 の decisions unit に「owner 裁定として残した」と1行書いて surface する。

**Escalation**: なし。

**When it does not work**: `RIKA-CLEAN` の stderr が上の Targets に無い file を出したら、その file が6役の記述を持つ別の面(`runtime.md`、`blind-sweep.md` 等)。同じ規則で**削る**(この Phase は rika-chan 側しか Targets に持たないので、doc-ops へ書き足すのはここではできない): pass 固有の手順なら文言を6役に依存しない形へ、定義なら、その定義が Phase 1 の持ち出し先に既に在ることを確かめてから消す ── 可視条件は `grep -rF '<その定義の実質の1文>' skills/doc-ops/reference/` が1件以上。0件なら Phase 1 の棚卸しが漏れていたということで、これは計画の穴なので止めて owner に返す(Targets を走行中に doc-ops 側へ広げない)。計画の Targets 節は書き換えない: Global Constraints の1番の道を通り、`_dev/plan/doc-ops-skill.observed.md` に `phase 2: added <path> (found by RIKA-CLEAN)` を1行書いて、その path と `observed.md` を同じ commit に入れる。その file の中で**行を書き換えた**なら、書き換え1行につき `phase 2: <path> :: <HEAD の行の逐語> :: <今の行の逐語>` も1行ずつ書く ── `NO-COLLATERAL` はこの対に載っている置換しか許さない(行を足すのは許さない。削るだけなら対は要らない)。hit が `skills/rika-chan/reference/repo-rulings.md` の owner 裁定なら削らない。計画の `allow` 表は走行中に書き換えられないので、`_dev/plan/doc-ops-skill.observed.md` に `phase 2: owner ruling kept at skills/rika-chan/reference/repo-rulings.md :: <その行の逐語>` を1行書く ── `RIKA-CLEAN` はこの形の行だけを4つ目以降の除外として読み、しかもその文言が HEAD のその file の行に逐語で在ることを確かめるので、任意の行を許す抜け道にはならない。書いたら `observed.md` をその commit に入れ、Phase 5 の decisions unit にも「owner 裁定として残した」と書いて surface する(owner の行は消さない)。`REPOSHAPE-EXACT` が落ちたら、11行目か85行目の置換が Phase 0 の置換と1字違う ── `git diff skills/rika-chan/reference/repo-shape.md` を読んで、85行目の後半2文を巻き込んで消していないか、11行目の `(.gitignore / .env.example) belong to repo-docs:` 以降を残しているか確かめる。Phase 0 の block は両方の置換を `assert body.count(a) == 1` で1箇所ずつ当てているので、基線側が黙って外れることは無い。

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
cd ~/harness/agent-harness
python3 - <<'PY'
import hashlib, pathlib, re, subprocess, sys
ok, bad, reg = [], [], []

def label(name):
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['TRIGGER-EXACT', 'NO-ROLE-NAMES', 'NO-RIKA-MENTION',
        'GLOBAL-SHAPE-OK', 'RENDER-OK', 'BUDGET-OK',
        'RENDER-TESTS-OK']

G = pathlib.Path("harness/global/CLAUDE.md")
TRIGGER = ("- When a decision has been reached, read the doc-ops skill and record it there. "
           "It holds the roles, the ledger forms, and the state layer.")

@label("TRIGGER-EXACT")
def _():
    # 逐語1行。shell の grep は使わない ── pattern が `-` で始まると option として読まれ、
    # この環境の grep(ugrep 7.8.4)は `invalid option` を返して exit 2 になる(実測)。
    return [] if TRIGGER in G.read_text(encoding="utf-8").splitlines() else \
           ["the trigger line is not in harness/global/CLAUDE.md verbatim"]

@label("NO-ROLE-NAMES")
def _():
    # 役名は大小を問わず数える。引き金1行だけは、単数形 `a decision has been reached` で
    # 役名 `decisions` を含まないので、行ごと除いてから数えてよい(TRIGGER-EXACT が逐語を保証する)。
    pat = re.compile(r"\bTODO\b|\bSTATUS\b|\bdecisions\b|\barchive\b|\bknowledge\b|\brulings\b"
                     r"|\bFour roles\b|\bMust-read\b", re.I)
    out = []
    for i, line in enumerate(G.read_text(encoding="utf-8").splitlines(), 1):
        if line == TRIGGER: continue
        if pat.search(line):
            out.append(f"{i}: {line.strip()[:120]}")
    return out

@label("NO-RIKA-MENTION")
def _():
    # `.` を escape しない `rika.chan` は `rikaXchan` にも当たる。区切りは `-` か空白だけ。
    pat = re.compile(r"rika[-\s]?chan", re.I)
    return [f"{i}: {l.strip()[:120]}"
            for i, l in enumerate(G.read_text(encoding="utf-8").splitlines(), 1) if pat.search(l)]

@label("GLOBAL-SHAPE-OK")
def _():
    # 見出しと bullet を「数える」のはやめる ── 数が合ったまま節の中に散文を
    # 足せば通ってしまい、done_criteria の「language 規則と引き金1行だけ」を
    # 見ていない。file 全体を組み立て直して1 byte 照合する。
    import difflib
    base = {}
    for line in pathlib.Path("_dev/plan/doc-ops-skill.baseline.txt").read_text().splitlines():
        q = line.split()
        if len(q) == 3 and q[0] == "bytes": base["bytes"] = q[2]
        if len(q) == 2: base[q[0]] = q[1]
    out = [f"baseline has no {k} row" for k in ("langpolicy", "globalhead", "bytes") if k not in base]
    if out: return out
    lines = G.read_text(encoding="utf-8").splitlines(keepends=True)
    s = next((i for i, l in enumerate(lines) if l.startswith("## Language policy")), None)
    if s is None: return ["harness/global/CLAUDE.md has no '## Language policy' heading"]
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    head, lp = "".join(lines[:s]), "".join(lines[s:e])
    if hashlib.sha256(head.encode()).hexdigest() != base["globalhead"]:
        out.append("what stands above '## Language policy' changed; this phase must not touch it")
    if hashlib.sha256(lp.encode()).hexdigest() != base["langpolicy"]:
        out.append("the Language policy section changed; this phase must not touch it")
    want = head + lp + "## Documentation governance\n\n" + TRIGGER + "\n"
    got = "".join(lines)
    if got != want:
        d = "".join(difflib.unified_diff(want.splitlines(keepends=True),
                                         got.splitlines(keepends=True), "want", "got"))
        out.append("the file is not exactly head + Language policy + "
                   "'## Documentation governance' + blank + the trigger line:\n" + d[:2000])
    if G.stat().st_size >= int(base["bytes"]):
        out.append(f"did not shrink: {G.stat().st_size} vs {base['bytes']}")
    return out

def shell(name, cmd):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]

shell("RENDER-OK", "python3 scripts/render_harness.py --check")
shell("BUDGET-OK", "python3 -m unittest tests.test_context_budget")
shell("RENDER-TESTS-OK", "python3 -m unittest tests.test_render_harness")

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
PY
```
期待: exit 0 で、stdout が `TRIGGER-EXACT NO-ROLE-NAMES NO-RIKA-MENTION GLOBAL-SHAPE-OK RENDER-OK BUDGET-OK RENDER-TESTS-OK` の7語ちょうど。`TRIGGER-EXACT` を先に置くのは、`NO-ROLE-NAMES` が「引き金1行を除いてから数える」ので、その1行が逐語であることを先に確かめておく必要があるため。この顔ぶれと順番は block 末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**Escalation**: なし。

**When it does not work**: `render_harness.py --check` が差分を出したら、`--check` なしで1回走らせてから再度 `--check`。それでも差分が残るなら、`harness/generated/AGENTS.md` を手で編集していないか `git diff` で確かめる(この file は生成物で、手編集は render-guard hook が surface する)。`tests/test_write_guards.py:92` は `harness/global/CLAUDE.md` の**存在**を主張する(`self.assertTrue(target.is_file(), ...)`)── path を動かさない限り緑のまま。中身を読む test は在る ── `tests/test_render_harness.py:76-81` の `test_global_contains_only_exact_claude_guidance` が `render_harness.CLAUDE_GLOBAL.read_text().strip()` を `render_global()` の出力に `assertIn` する。だからこの Phase は編集後に必ず再 render する必要があり、上の Validation はこの test module を名指しで走らせている(`RENDER-TESTS-OK`)。`tests/test_harnessctl.py:53` にも同じ path が出るが、そちらは仮 repo を組み立てる fixture の dict の key で、実 file への検査ではない。`tests/test_context_budget.py` は上限だけを見る(`assertLessEqual`、下限は無い)ので、縮めて落ちることは無い。

---

### Phase 4: rika-chan に doc-ops 先行の hook を足す

**Targets**:
- create: `skills/doc-ops/scripts/mark_ran.py`(`scripts/` directory はこの file と一緒にここで生まれる ── git は空 directory を持てないので Phase 1 では作れない)
- create: `skills/rika-chan/reference/doc_ops_gate.py`(拒否時に `~/.local/state/agent-harness/doc-ops/refusals.log` へ1行追記する)
- modify: `skills/doc-ops/SKILL.md`(frontmatter に `hooks:`、hot path の最後に mark の1行)
- modify: `skills/rika-chan/SKILL.md`(frontmatter に `hooks:`)
- create/modify: `_dev/plan/doc-ops-skill.observed.md`(**下の回復手順を踏んだときだけ**。この Phase が最初に作ることがある ── Phase 5 の Targets にも在り、Phase 5 は追記する側。無ければ作り、在れば末尾に足す)
- test: `MECHANISM-OBSERVED`(下の Validation の中で、両 script に JSON を直接流し込む)、`python3 scripts/skillctl.py validate --all`
  ── 両 script に `--self-test` は**要求しない**。script が自分で名乗る自己検査は、script と同じ人が書くので `print("ok")` の stub でも緑になる(この Phase の Validation 冒頭がそう書いている)。`MECHANISM-OBSERVED` がその役を丸ごと引き取るので、ここで `--self-test` を**成果物として挙げると、誰も走らせない約束が Targets に残る**。

**Interfaces**:
  - Consumes: Phase 1 の `skills/doc-ops/SKILL.md` と、Phase 1 が `ALLOWED_FRONTMATTER_KEYS` に `hooks` を足した `scripts/skillctl.py`。Phase 2 の rika-chan SKILL.md。Phase 0 の `_dev/plan/doc-ops-skill.baseline.records.txt` から `skills/` で始まる行の集合。
  - Produces: **Claude Code の面で** `doc-ops` を通さずに rika-chan を起動すると、**最初の tool 呼び出し**が exit 2 で拒まれる状態。この Phase が書き換えるのは repo の中の正本 `skills/rika-chan/` だけなので、その状態が実際に配られているのは `~/.claude/skills/rika-chan` がこの正本への symlink である間だけ ── Phase 5 の `SYMLINK-OK` が doc-ops と rika-chan の両方についてそれを見る。**この計画が観測するのは Claude Code の面だけ**で、codex 面(`~/.agents/skills/rika-chan`)で hook が走るかどうかは測らない ── 仕組みは Claude Code の skill frontmatter hook で、この repo に先例が無く(`grep -l '^hooks:' skills/*/SKILL.md` が空)、`~/.agents/skills` は複数の runtime が**共有して読む**面で、この repo がそこについて書き留めているのは **OpenCode** が読み取り専用の消費者だということだけである(`docs/decisions/2026-07-19-opencode-hardening.md:8`「OpenCode is a read-only consumer of the existing `.agents/skills` surface, not a third canonical or runtime tree.」、`docs/STATUS.md:88`「OpenCode reads the existing `.agents/skills` tree without gaining a third install surface.」)── **この2行は OpenCode について述べたもので、codex runtime が skill frontmatter の hook をどう扱うかは述べていない。** 引くのは「その面を共有する消費者が他にも居る」ことまでで、codex の挙動の根拠にはならない。根拠が無いのは文字どおり**この repo に記述が無い**からで、外の文書も Claude 式の SKILL.md frontmatter hook に当たるものを codex について定めていない(OpenAI が文書にしているのは plugin 同梱の lifecycle hook ── `https://developers.openai.com/plugins/build/plugins` が 「When your plugin is enabled, the Codex runtime can load lifecycle hooks from your plugin alongside user, project, and managed hooks.」と定め、その発見先を 「Codex discovers `hooks/hooks.json` by default」と 書いている。`https://learn.chatgpt.com/docs/hooks` はさらに具体で、置き場を 「Codex discovers hooks next to active config layers in either of these forms: `hooks.json` [or] inline `[hooks]` tables inside `config.toml`」と定め、event 名には `PreToolUse`・`PostToolUse` が在る ── **event 名は同じでも、装填の単位が違う**。Codex 側は config 層(user / project / managed)と plugin で、skill の起動に紐づく宣言は無い。同じ頁は 「Plugin-bundled hooks are non-managed hooks, so Codex skips them until the user reviews and trusts the current hook definition.」とも言う ── つまり **粒度は plugin、置き場は `hooks/hooks.json`、既定は不発火**で、skill 単位でも SKILL.md の frontmatter でもない。`https://developers.openai.com/plugins/guides/submit-claude-plugin` の 「Adapt command hooks for the Codex hook runtime」も同じ粒度を 指す。どちらの頁も、同じ面に置いた SKILL.md の frontmatter が読まれるとは書いていない)。**この機械で実測した**(2026-09-24、`codex-cli 0.156.1`): codex は現に hook を走らせており、その宣言は `~/.codex/hooks.json` に在って、形は Claude Code と**同じ入れ子**(`hooks: { <Event>: [ { hooks: [ {type, command, timeout} ] } ] }`)。信頼も同じ形で要り、`~/.codex/config.toml` の `[hooks.state."<hooks.json の path>:<event>:<i>:<j>"]` に entry が立って初めて走る(`codex --dangerously-bypass-hook-trust` という逃げ道が在ることが、既定では走らないことの裏)。つまり **codex に足りないのは hook ではなく、skill の起動に紐づけて装填する道**である。だからこの計画は「codex に hook が無い」とは言わない ── 言えるのはこうである: **`skills/rika-chan/SKILL.md` の frontmatter に書いた hook は codex 面では装填されない**(codex が hook を探すのは config 層と plugin で、`~/.agents/skills/*/SKILL.md` ではない)。同じ gate script は codex 面でも**そのまま動く** ── 止めているのは script の互換性ではなく、装填の粒度だけ。両面が**同じ正本の symlink** である以上 file は1つで、違うのは runtime が hook を読むかどうかだけ ── 配られる file が両面で同じことは `SYMLINK-OK` が見る。codex 面にも順序を強制したい場合は下の「採らなかった案」を見ること(owner の判断)。Phase 5 の done_criteria 観測(例2)がこれを読む。合わせて次の2つの名前と形を Phase 5 に渡す ── Phase 5 の `OBSERVED` はこの2つを前提に書かれている。(a) marker: `~/.local/state/agent-harness/doc-ops/<session_id>.ran`(`mark_ran.py` が作る ── 落ちるのは doc-ops の走行で**最初に成功した** tool 呼び出しの後で、`PostToolUse` は成功した呼び出しにしか発火しないため。観測1がこの path を名指し、`OBSERVED` は親 directory と `.ran` 拡張子でそれが `mark_ran.py` の産物かを判定する)。(b) 拒否 log: `~/.local/state/agent-harness/doc-ops/refusals.log`(`doc_ops_gate.py` が拒否ごとに1行追記。行は `<YYYY-MM-DDThh:mm:ssZ> session=<id> tool=<name|-> seq=<n>` ちょうど ── 時刻は UTC で末尾 `Z`、`seq` は session ごとに1から、session を名指さない stdin での拒否は**書かない**)。回復手順を踏んだ場合にだけ `_dev/plan/doc-ops-skill.observed.md`(`phase 4: ...` 行。踏まなければ存在しない)。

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

測れた場合の実装 ── 両側が同じ session 識別子を hook の stdin から取るので、環境変数を推測しない:

- `skills/doc-ops/scripts/mark_ran.py`: stdin の JSON から session 識別子を読み、`~/.local/state/agent-harness/doc-ops/<id>.ran` を作る。この script に `--self-test` は要らない ── 同じ3点(作る・二度目も成功する・識別子が無ければ exit 2)を、下の `MECHANISM-OBSERVED` が tmpdir を `HOME` に見立てて**外から**確かめる。
- `skills/rika-chan/reference/doc_ops_gate.py`: stdin の JSON から同じ識別子を読み、marker が無ければ stderr に `run the doc-ops skill first` を出して exit 2、在れば exit 0。**拒んだときは1行追記する** ── `~/.local/state/agent-harness/doc-ops/refusals.log` へ `<YYYY-MM-DDThh:mm:ssZ> session=<id> tool=<name または -> seq=<n>` の形で(`<name>` は stdin の JSON の `tool_name` をそのまま。key が無ければ `-` ちょうど ── この2択以外を書かない。Phase 5 の観測2は `tool=-` でないことを「hook 経由で拒まれた」証として使うので、payload に無い名前を捏造する gate ではその判定が空になる)(時刻は UTC・末尾 `Z` 固定。offset 形式や tz 無しを許すと、読む側が aware と naive を比べて `TypeError` になる ── Phase 4・Phase 5 とも正規表現で `Z` を要求する)(field 名を付けるのは Phase 5 が正規表現1本で解けるようにするため。`seq` は、その session について log に既に在る行数 + 1 ── 拒否は `once` で1回に絞られない(exit 2 は「成功した走行」ではないので hook は外れず、doc-ops を通すまで毎 tool 呼び出しで拒み続ける)ので、その session の log は `1`・`2`・`3`… と伸びる。`seq=1` の行が**最初の拒否**であることは変わらないので、Phase 5 の観測2はその `seq=1` を要求して「**最初の**一手で拒まれた」ことを見る ── 伸びること自体は観測2の判定を弱めない(要求は「`seq=1` の行が在る」であって「`seq=1` の行しか無い」ではない)。数えているのが本当に session ごとの連番であることは Phase 4 の probe が見る ── 同じ session で二度拒ませて `1`・`2` を要求するので、`seq` に定数を書く gate はそこで赤になる(1回しか拒ませない probe では定数と区別が付かない)。追記に失敗しても拒否そのものは変えない。log は証拠であって門ではない)。この log が、別 session で起きた拒否を機械で確かめる唯一の手掛かりになる(Phase 5 の観測2)。stdin が session を名指さないときは exit 2 で、log には**書かない** ── 帰属先の session が無い行を残すと、Phase 5 の観測2が session ごとに数える `seq` が狂う。この script にも `--self-test` は要らない ── marker の有無で exit が 2/0 に分かれることは、下の `MECHANISM-OBSERVED` が外から確かめる。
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

doc-ops 側は PostToolUse にする ── skill が起動して最初に**成功した** tool 呼び出しの後に marker が落ちる。`PostToolUse` は文書で 「**After a tool call succeeds**」と定められており(https://code.claude.com/docs/en/hooks の event 表。失敗した呼び出しは別 event の `PostToolUseFailure` が受ける)、**失敗した呼び出しでは発火しない**。これは機構を壊さない ── `once` は成功した走行でしか外れないので、doc-ops の最初の何手かが失敗している間 hook は装填されたまま残り、最初の成功で marker が落ちる。落ちない世界は「その session の doc-ops 走行で tool 呼び出しが1つも成功しなかった」ときだけで、hot path の4手は script を走らせるので、そこまで行けば必ず1つは成功している。`mark_ran.py` は成功すれば exit 0 なので、`once: true` はここでは素直に効く(**成功した**1回で外れる)。rika-chan 側の gate は逆で、拒むときに exit 2 を返すため hook は**外れない** ── その非対称が `once` の定めそのものである。Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**。

**Acceptance**: 下の Validation が JSON を直接流し込んで、marker 無しで拒み・mark 後に通し・別 session では拒み・二度目の mark も通り・session 不明では拒むことを観測する。拒否 log の `tool=` が payload の `tool_name` そのもの(渡した側は `Bash`、渡さなかった側は `-`)であることまで見る ── 定数を書く gate でも行の**形**は満たしてしまい、Phase 5 の観測2が使う `tool=-` の判定が空になるため。両 SKILL.md の frontmatter が上の `hooks:` block を **1字違わず**持ち、かつ両 file が HEAD の姿に**行の追加だけ**で到っている(足された行は hooks block と、doc-ops 側の hot path 1行に尽きる ── HEAD に在った行の書き換えも削除も赤)、`skillctl.py validate --all` が通り、`registry.toml` の skill 名の集合が基線の集合に `doc-ops` を足したものと一致する ── 基線から消えた名前が無く、増えた名前は `doc-ops` と、`observed.md` がその1行**だけ**からなる行で `phase 4: foreign skill <名前> added to registry.toml outside this plan` と名指し、**かつその名前を `registry.toml` に入れた commit の subject がこの計画の形(`<type>(doc-ops): <what> (phase N)`)ではない**ものだけ ── observed.md の行は主張なので、`git log -S` で裏を取ってから通す。範囲では決まらない: 別 session の commit も、この計画を走らせている間に打たれれば範囲に入る。この Phase が rika-chan に足す新しい生きた file(`doc_ops_gate.py`)に6役の語が1つも無く、この Phase が rika-chan で触った file が `SKILL.md` とその gate の2つに尽きる ── Phase 2 の `RIKA-CLEAN` はこの Phase の前に走り終えているので、ここで見なければ新しい file はどの検査にも掛からない。この Phase は機構が**宣言された**ことまでを見る ── 実際に rika-chan の最初の一手が拒まれることは live session でしか観測できないので、Phase 5 の観測2がそれを担う。

**Validation**: Phase 0〜3 と同じく1つの python process にまとめる。script は `--self-test` を自分で名乗るだけでは信用しない ── 同じ block が独立に JSON を流し込んで、marker が本当に落ちるか、gate が本当に exit 2 を返すかを見る(`--self-test` は script と同じ人が書くので、`print("ok")` だけの stub でも通ってしまう)。

```bash
cd ~/harness/agent-harness
python3 - <<'PY'
import datetime, difflib, json, os, pathlib, re, subprocess, sys, tempfile

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]
ok, bad, reg = [], [], []

def label(name):
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['MECHANISM-OBSERVED', 'HOOKS-DECLARED', 'HOTPATH-MARK', 'RIKA-VOCAB-OK',
        'SKILLS-DELTA-DOC-OPS', 'VALIDATE-ALL-OK']

MARK = "skills/doc-ops/scripts/mark_ran.py"
GATE = "skills/rika-chan/reference/doc_ops_gate.py"
# hot path の5手目。Global Constraints が逐語で固定した文言の1つ。下の2つの検査は
# 「この句を含む行」ではなく「strip したらこの文字列ちょうど」で当てる ── 含む行を
# 許すと、同じ行に別の command や註を書き足した5手目が通る。
HOTLINE = ("- Mark the run: the skill's PostToolUse hook runs `scripts/mark_ran.py` on this run's "
           "first successful tool call; nothing to type here.")
# refusals.log の時刻。UTC・末尾 `Z` だけを通す ── offset 形式や tz 無しを許すと、
# Phase 5 が aware な cutoff と比べたときに TypeError になる。
TS = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)"

def feed(script, payload, home):
    env = dict(os.environ, HOME=str(home))
    return subprocess.run([sys.executable, script], input=json.dumps(payload),
                          capture_output=True, text=True, env=env)

@label("MECHANISM-OBSERVED")
def _():
    # 両 script を、hook が渡すのと同じ形の JSON で直接動かす。tmpdir を HOME に見立てる。
    out = []
    with tempfile.TemporaryDirectory() as d:
        home = pathlib.Path(d)
        sid = "probe-session-0001"
        # hook payload と同じ key。`tool_name` を入れるのは、log の `tool=` が本当に
        # payload から来ているかを下で見るため ── 定数を書く gate でも `tool=(\S+)` の
        # 形だけは満たしてしまい、Phase 5 の観測2の `tool=-` 判定が空になる。
        payload = {"session_id": sid, "tool_name": "Bash"}
        marker = home / ".local" / "state" / "agent-harness" / "doc-ops" / f"{sid}.ran"
        r = feed(GATE, payload, home)
        if r.returncode != 2:
            out.append(f"gate with no marker exited {r.returncode}, expected 2")
        if "run the doc-ops skill first" not in (r.stderr + r.stdout):
            out.append("gate's refusal does not carry 'run the doc-ops skill first'")
        # 拒んだ gate が自分で marker を置いていないこと。置く gate でも下の
        # 「mark して通る」列はそのまま緑になるので、ここで見なければ marker は
        # 「doc-ops が走った」ことの証拠でなくなり、Phase 5 の観測1が空証明になる。
        if marker.exists():
            out.append(f"the gate created {marker} while refusing, so the marker no longer proves "
                       "that doc-ops itself ran")
        # 同じ session で**二度**拒ませる。拒否が1回きりの probe では、`seq` に定数 1 を
        # 書く gate がそのまま通り、「session ごとに1から数える」という約束を誰も見て
        # いないことになる。二度目は tool 名も変える ── `tool=` が payload から来て
        # いることも、1件だけの一致では決まらない。
        r = feed(GATE, {"session_id": sid, "tool_name": "Read"}, home)
        if r.returncode != 2:
            out.append(f"the gate's second refusal in the same session exited {r.returncode}, "
                       "expected 2")
        r = feed(MARK, payload, home)
        if r.returncode != 0:
            out.append(f"mark_ran exited {r.returncode}: {r.stderr.strip()[:200]}")
        if not marker.is_file():
            out.append(f"mark_ran did not create {marker}")
        r = feed(GATE, payload, home)
        if r.returncode != 0:
            out.append(f"gate after the marker exited {r.returncode}, expected 0")
        # 別 session の marker では通らないこと
        r = feed(GATE, {"session_id": "probe-session-0002"}, home)
        if r.returncode != 2:
            out.append(f"gate for a different session exited {r.returncode}, expected 2")
        # 冪等: 二度目の mark も成功する(`once: true` が効かなかった場合の吸収)
        r = feed(MARK, payload, home)
        if r.returncode != 0:
            out.append(f"a second mark_ran exited {r.returncode}, expected 0 (it must be idempotent)")
        # session を名指さない stdin は**両側とも** exit 2(推測で通さない)。
        # mark 側だけ見ても、gate が session 無しを素通りさせないことは示せない。
        r = feed(MARK, {}, home)
        if r.returncode != 2:
            out.append(f"mark_ran with no session id exited {r.returncode}, expected 2")
        r = feed(GATE, {}, home)
        if r.returncode != 2:
            out.append(f"the gate with no session id exited {r.returncode}, expected 2 "
                       "(a sessionless stdin must not be read as a marked session)")
        # Phase 5 の観測2は、gate が残す log の**形**に全面的に依存している。
        # exit code だけを見て通すと、log を書かない gate や field 名の違う gate が
        # この Phase を抜けて、Phase 5 で初めて落ちる。ここで形を確かめる。
        log = home / ".local" / "state" / "agent-harness" / "doc-ops" / "refusals.log"
        if not log.is_file():
            out.append(f"the gate refused three times but wrote no {log.name}")
        else:
            # 空行を飛ばさない。飛ばすと、正しい行の間に空行を挟む gate が通り、
            # 「拒否1回につき1行」という log の形が守られているとは言えなくなる
            # (飛ばした上で元の行と `zip` していたので、空行が1本在るだけで
            # `bad_lines` が別の行を指す取り違えも起きていた)。`strip()` も外す ──
            # 前後に空白を足した行も、この形の行ではない。
            lines = log.read_text(encoding="utf-8").splitlines()
            rows = [re.match(r"^" + TS + r" session=(\S+) tool=(\S+) seq=(\d+)$", l)
                    for l in lines]
            if any(m is None for m in rows):
                bad_lines = [repr(l) for l, m in zip(lines, rows) if m is None]
                out.append("refusals.log has lines that are not "
                           "'<YYYY-MM-DDThh:mm:ssZ> session=<id> tool=<name|-> seq=<n>': "
                           + "; ".join(bad_lines[:3]))
            else:
                # log に居てよい session はこの2つだけ。session を名指さない stdin での
                # 拒否は「書かない」が仕様なので、3つ目の session id が現れたら赤。
                seen_ids = {m.group(2) for m in rows}
                if seen_ids != {sid, "probe-session-0002"}:
                    out.append(f"refusals.log names sessions {sorted(seen_ids)}, expected "
                               f"exactly {sorted({sid, 'probe-session-0002'})} "
                               "(a sessionless refusal must not be logged)")
                mine = [m for m in rows if m.group(2) == sid]
                other = [m for m in rows if m.group(2) == "probe-session-0002"]
                # tool 名は payload から来たものちょうど。`tool_name` を渡した側は
                # `Bash`、渡さなかった側は `-`。どちらかが定数なら、そこで割れる。
                if [m.group(3) for m in mine] != ["Bash", "Read"]:
                    out.append(f"refusals.log tool for {sid} is {[m.group(3) for m in mine]}, "
                               "expected ['Bash', 'Read'] (the gate must write each payload's "
                               "own tool_name, not a constant)")
                if [m.group(3) for m in other] != ["-"]:
                    out.append("refusals.log tool for the second session is "
                               f"{[m.group(3) for m in other]}, expected ['-'] (a payload with no "
                               "tool_name must write '-', which is what Phase 5 tests against)")
                if [m.group(4) for m in mine] != ["1", "2"]:
                    out.append(f"refusals.log seq for {sid} is {[m.group(4) for m in mine]}, "
                               "expected ['1', '2'] (two refusals before the mark: seq counts "
                               "within one session and starts at 1, so a constant fails here)")
                if [m.group(4) for m in other] != ["1"]:
                    out.append("refusals.log seq for the second session is "
                               f"{[m.group(4) for m in other]}, expected ['1'] "
                               "(seq counts per session, not across the log)")
                for m in rows:
                    try:
                        ts = datetime.datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
                    except ValueError:
                        out.append(f"refusals.log timestamp {m.group(1)!r} is not ISO 8601"); continue
                    if ts.utcoffset() != datetime.timedelta(0):
                        out.append(f"refusals.log timestamp {m.group(1)!r} is not UTC")
    return out

@label("HOOKS-DECLARED")
def _():
    # 部分文字列の有無では、event・matcher・command・once が同じ1つの hook に属することを示せない。
    # 計画は block を逐語で固定しているので、切り出した block を1字単位で照合する。
    want = {
     "skills/doc-ops/SKILL.md": '''hooks:
  PostToolUse:
    - matcher: "*"
      hooks:
        - type: command
          command: "python3 $HOME/.claude/skills/doc-ops/scripts/mark_ran.py"
          once: true''',
     "skills/rika-chan/SKILL.md": '''hooks:
  PreToolUse:
    - matcher: "*"
      hooks:
        - type: command
          command: "python3 $HOME/.claude/skills/rika-chan/reference/doc_ops_gate.py"
          once: true''',
    }
    out = []
    for path, block in want.items():
        text = pathlib.Path(path).read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        if not m:
            out.append(f"{path}: no --- frontmatter block at the top of the file"); continue
        fm = m.group(1).splitlines()
        # top-level key の重複を先に潰す。YAML は後勝ちなので、2つ目の空の `hooks:` を
        # 足せば機構は死ぬのに、1つ目だけを見る検査は緑のままになる。
        # 実測: `skillctl.py` の frontmatter 検査も外部 validator も重複 key を弾かない。
        tops = [re.match(r"^([A-Za-z0-9_-]+):", l) for l in fm]
        names = [x.group(1) for x in tops if x]
        dup = sorted({k for k in names if names.count(k) > 1})
        if dup:
            out.append(f"{path}: frontmatter declares {dup} more than once (YAML takes the last)")
        if names.count("hooks") != 1:
            out.append(f"{path}: frontmatter has {names.count('hooks')} top-level 'hooks:' lines, expected 1")
            continue
        i = next(k for k, l in enumerate(fm) if l.startswith("hooks:"))
        j = next((k for k in range(i + 1, len(fm)) if re.match(r"^[A-Za-z0-9_-]+:", fm[k])), len(fm))
        got = "\n".join(fm[i:j]).rstrip()
        if got != block:
            out.append(f"{path}: the hooks block is not the one this plan fixes.\n--- want ---\n{block}\n--- got ---\n{got}")
            continue
        # block が逐語でも、file の残りが HEAD のままとは限らない。HEAD からの行 diff が
        # **insert だけ**で、足された行が hooks block(と doc-ops 側の hot path 1行)に
        # 尽きることを見る ── この Phase は「宣言を足す」だけで、他の行には触らない。
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{path}: not readable at HEAD, so the added lines cannot be isolated"); continue
        # 行末まで含めて取る ── `splitlines()` だけだと、末尾の改行を落とした書き換えが
        # diff に出ず、「足しただけ」の検査が素通りする(実測: 今の rika-chan の SKILL.md は
        # 改行で終わり、それを削っても `splitlines()` の結果は変わらない)。改行の増減は
        # 下の `insert だけ` の判定で replace として出る。
        was, now = r.stdout.splitlines(keepends=True), text.splitlines(keepends=True)
        ops = [o for o in difflib.SequenceMatcher(None, was, now).get_opcodes() if o[0] != "equal"]
        if any(o[0] != "insert" for o in ops):
            out.append(f"{path}: lines present at HEAD were changed or deleted, not only added to; "
                       f"the line diff is {ops}")
            continue
        # 空行も「足された行」として数える。捨てると、両 SKILL.md のどこにでも空行を
        # 足せてしまい、Acceptance の「足されたのは hooks block(と hot path の1行)に
        # 尽きる」が空文になる。この Phase が足すのは下の `allowed` の行ちょうどで、
        # その中に空行は無いので、空行が1本でも足されていればここで名指される。
        added = [l.rstrip("\n") for o in ops for l in now[o[3]:o[4]]]
        allowed = list(block.splitlines())
        if path == "skills/doc-ops/SKILL.md":
            # 許すのは「その句を含む行」ではなく**この行そのもの**。含む行を許して
            # それをそのまま allowed に積むと、同じ行に書き足した command や散文が
            # 「許した行」として自分を通してしまう。
            hot = [l for l in added if l.strip() == HOTLINE]
            near = [l.strip()[:90] for l in added if "mark_ran.py" in l and l.strip() != HOTLINE]
            if len(hot) != 1:
                out.append(f"{path}: {len(hot)} added lines are the hot-path mark line verbatim, "
                           f"expected 1 (near misses: {near[:3]})")
            allowed += hot
        if sorted(added) != sorted(allowed):
            out.append(f"{path}: the added lines are not exactly the ones this plan fixes: "
                       f"unexpected {[l for l in added if l not in allowed][:5]}, "
                       f"missing {[l for l in allowed if l not in added][:5]}")
    return out

@label("HOTPATH-MARK")
def _():
    # Phase 1 は hot path を4手で書き、この行を書かないことになっている(Phase 1 の
    # SKILLMD-OK が書いてあれば赤にする)。足すのはこの Phase ── hook と同じ commit で。
    # file 全体ではなく `## Hot path` 節の中を見る ── 別の見出しの下に置いても通る検査では、
    # 「hot path の5手目」を見たことにならない。
    body = pathlib.Path("skills/doc-ops/SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"(?m)^## Hot path\s*$", body)
    if not m:
        return ["skills/doc-ops/SKILL.md に '## Hot path' 見出しが無い"]
    rest = body[m.end():]
    n = re.search(r"(?m)^## ", rest)
    hot = rest[:n.start()] if n else rest
    # 「含む」ではなく、strip したら HOTLINE ちょうどの行がちょうど1本。
    at = [l for l in hot.splitlines() if l.strip() == HOTLINE]
    # 1本在るだけでは「5手目」にならない ── Phase 1 の4手順の**前**に置いても通る。
    # 節を箇条の列に畳んで、長さが5で、最後がこの行であることまで見る。
    def bulletlist(sec):
        """`- ` で始まる行から、次の `- ` か空行までを1つの箇条として畳んで返す。"""
        items, cur = [], None
        for l in sec.splitlines():
            if l.lstrip().startswith("- "):
                if cur is not None:
                    items.append(" ".join(cur.split()))
                cur = l.lstrip()[2:]
            elif cur is not None:
                if l.strip():
                    cur += " " + l
                else:
                    items.append(" ".join(cur.split()))
                    cur = None
        if cur is not None:
            items.append(" ".join(cur.split()))
        return items
    items = bulletlist(hot)
    want_last = " ".join(HOTLINE[2:].split())
    if len(at) == 1 and len(items) == 5 and items[-1] == want_last:
        return []
    if len(at) == 1:
        tail = items[-1][:70] if items else "(no bullets)"
        return [f"skills/doc-ops/SKILL.md の '## Hot path' 節は、Phase 1 の4手順のあとに "
                f"この行を**5手目として最後に**置く形であるべきだが、箇条は {len(items)} 本で "
                f"末尾は {tail!r}"]
    near = [l.strip()[:90] for l in hot.splitlines() if "mark_ran.py" in l and l.strip() != HOTLINE]
    where = " (file の別の場所には在る)" if HOTLINE in body else ""
    return [f"skills/doc-ops/SKILL.md の '## Hot path' 節に {HOTLINE!r} の行が {len(at)} 本、"
            f"1本であるべき{where} ── この Phase が hook と一緒に足す5手目。惜しい行: {near[:3]}"]

@label("RIKA-VOCAB-OK")
def _():
    # Phase 2 の `RIKA-CLEAN` は Phase 2 の時点の rika-chan しか見ていない。この Phase は
    # そのあとに**新しい生きた file** を rika-chan へ足す(`doc_ops_gate.py`)ので、そこに
    # 6役の語を書いても、どの Phase の Acceptance にも掛からない。同じ語彙でここで見る。
    pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                     r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    out = []
    g = pathlib.Path(GATE)
    if not g.is_file():
        out.append(f"{GATE} is not there")
    else:
        hits = [f"{i}: {l.strip()[:100]}"
                for i, l in enumerate(g.read_text(encoding="utf-8").splitlines(), 1) if pat.search(l)]
        if hits:
            out.append(f"{GATE} carries six-role vocabulary: " + "; ".join(hits[:5]))
    # この Phase が rika-chan で触ってよいのはその2つだけ。`RIKA-CLEAN` はもう走らないので、
    # ここで面を閉じておかないと、他の file への書き足しが Phase 2 の判定をすり抜ける。
    allowed = {GATE, "skills/rika-chan/SKILL.md"}
    changed = set(zsplit(subprocess.run(
        ["git", "diff", "-z", "--name-only", "HEAD", "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    changed |= set(zsplit(subprocess.run(
        ["git", "ls-files", "-z", "--others", "--exclude-standard",
         "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    stray = sorted(q for q in changed
                   if q not in allowed and not q.startswith("skills/rika-chan/_dev/"))
    if stray:
        out.append(f"this phase changed files under skills/rika-chan that it does not own: {stray} "
                   f"(it may touch {sorted(allowed)} only)")
    return out

@label("SKILLS-DELTA-DOC-OPS")
def _():
    import tomllib
    was = {l.split("/", 1)[1] for l in
           pathlib.Path("_dev/plan/doc-ops-skill.baseline.records.txt").read_text().splitlines()
           if l.startswith("skills/")}
    if not was: return ["baseline.records.txt has no skills/ rows"]
    now = set(tomllib.loads(pathlib.Path("registry.toml").read_text(encoding="utf-8"))["skills"])
    out = []
    added = now - was
    if "doc-ops" not in added:
        out.append(f"registry.toml does not add 'doc-ops' relative to the baseline "
                   f"(it adds {sorted(added)})")
    # 基線を取ったあとに別 session が skill を足していることがある。黙って許さず、観測 file
    # に1行書かせてから通す ── 判定を走行中に読み替えるのではなく、読み替えの条件そのものを
    # ここに書いておく。何が増えたかは必ず file に残る。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
    for name in sorted(added - {"doc-ops"}):
        want = f"phase 4: foreign skill {name} added to registry.toml outside this plan"
        # 部分文字列で見ると、観測 file の散文のどこかにこの語が入っているだけで免除に
        # なる。指示は「それ自身を1行で書く」なので、行として当てる。
        if not re.search(rf"(?m)^{re.escape(want)}$", obst):
            out.append(f"registry.toml also added {name!r}, which this plan did not. Confirm with "
                       "`git log --oneline -- registry.toml` that it is another session's, then write "
                       f"{want!r} as its own line in _dev/plan/doc-ops-skill.observed.md — or remove it")
            continue
        # observed.md の行は「別 session のもの」と主張するだけ。主張のまま通すと、
        # 自分で足した entry にこの1行を書けば免除になる。主張の裏を git で取る。
        # **範囲では決まらない** ── 別 session の commit も、この計画を走らせている間に
        # 打たれれば基線 commit から HEAD までの祖先に入る。決め手は subject の形で、
        # この計画の commit は Commit 節が `<type>(doc-ops): <what> (phase N)` と定めている。
        # 先に HEAD を見る。commit 歴だけを見ると、昔 別 session が足して**消した**
        # skill を この走行が今 足し直した場合、最新の toggle は その「削除」になり、
        # 外来の subject を持つので免除が通ってしまう。HEAD に entry が在ることを
        # 確かめて初めて、「最新の toggle は追加の側」が成り立つ。
        head = subprocess.run(["git", "show", "HEAD:registry.toml"],
                              capture_output=True, text=True)
        if head.returncode or not re.search(rf"(?m)^\[skills\.{re.escape(name)}\]$",
                                            head.stdout):
            out.append(f"registry.toml's entry for {name!r} is not in HEAD, so it is an "
                       "uncommitted edit of this run and not another session's, whatever "
                       "_dev/plan/doc-ops-skill.observed.md says about it")
            continue
        r = subprocess.run(["git", "log", "--format=%H\x1f%s", "-S", f"[skills.{name}]",
                            "--", "registry.toml"], capture_output=True, text=True)
        rows = [l.split("\x1f", 1) for l in r.stdout.splitlines() if "\x1f" in l]
        if not rows:
            out.append(f"registry.toml's entry for {name!r} is in no commit, so it is an "
                       "uncommitted edit of this run and not another session's")
        else:
            # `-S` は その文字列の出現数が変わった commit を**新しい順**に出す。
            # 今在る entry を入れたのは その中の**最新**の1本 ── 最後の1本(最古)を
            # 取ると、一度消してから入れ直した skill で最初の追加を掴み、外来判定が
            # 逆に出る。HEAD に在ることを上で確かめた以上、最新の toggle は「追加」の側。
            h, s = rows[0]
            if re.match(r"^[a-z]+\(doc-ops\): .*\(phase [0-5]\)$", s):
                out.append(f"the commit that put {name!r} into registry.toml ({h[:8]}) carries this "
                           f"plan's own subject form: {s!r}, so it is this run's work, not another "
                           "session's")
    if was - now:
        out.append(f"skills removed since the baseline: {sorted(was - now)}")
    return out

@label("VALIDATE-ALL-OK")
def _():
    r = subprocess.run("python3 scripts/skillctl.py validate --all", shell=True,
                       capture_output=True, text=True)
    return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-2000:]}{r.stderr[-2000:]}"]

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
PY
```
期待: exit 0 で、stdout が `MECHANISM-OBSERVED HOOKS-DECLARED HOTPATH-MARK RIKA-VOCAB-OK SKILLS-DELTA-DOC-OPS VALIDATE-ALL-OK` の6語ちょうど。`MECHANISM-OBSERVED` が両 script の `--self-test` を置き換える ── 同じ block が JSON を流し込んで、marker 無しで exit 2、mark 後に exit 0、別 session では exit 2、二度目の mark も exit 0、session を名指さない stdin では mark・gate とも exit 2 の6点を直接見る。両 script に `--self-test` は要求しない ── Targets の test 欄も `MECHANISM-OBSERVED` を挙げる。挙げたまま走らせないと、誰も検査しない約束が計画に残る。この顔ぶれと順番は block 末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

判定は件数ではなく**名前の差**なので、基線を取ったあとに別 session が別の skill を足していても、その名前がそのまま `skills added since the baseline` に並んで出る ── 何が増えたか見えるので、基線 file を書き換えて辻褄を合わせる必要が無い(件数で持つと、基線を実測値に直した瞬間に検査は「基線+1」を要求し続けて二度と緑にならない)。増えたのが別作業の skill だと `git log --oneline -- registry.toml` で確かめられたら、`_dev/plan/doc-ops-skill.observed.md` に `phase 4: foreign skill <名前> added to registry.toml outside this plan` をそのままの形で1行書く ── 判定を走行中に読み替えるのではなく、**この読み替えの条件を判定が最初から持っている**(その行が在る名前だけを除外し、在らなければ赤のまま)。計画 file も基線 file も書き換えない。記録先を観測 file にするのは、Phase 5 の decisions unit を待つと Phase 4 が Phase 5 に前方依存してしまうため(この計画は 0→1→2→3→4→5 の直列)。基線 file は書き換えない ── 基線を後から動かすと、それを読む他の Phase の判定が同時に緩む。

**Escalation**: 実測で PreToolUse hook の stdin に session を一意に名指す field が無かった場合 ── これは計画の穴。owner へ、次の2案と選択の可視条件を添えて返す: (a) marker を session ではなく `cwd` + mtime TTL で持つ(同じ repo で doc-ops を通してから N 分以内なら通す。可視条件: 実測で session field が無く、かつ `cwd` が両 hook の stdin に在る)、(b) 機構を諦めて rika-chan の hot path 冒頭に1文だけ置く(可視条件: 実測で `cwd` も無い)。**どちらも下流の代償を持つので、案そのものと一緒に代償を出す。** (a) はこの Phase の Produces である `<session_id>.ran` を消す ── その名前は Phase 5 の観測1・観測2・観測3が逐語で読んでいるので、(a) を採るなら Phase 5 の3観測を `cwd` + TTL の marker で書き直すところまでが1つの案であり、計画に戻って両 Phase を同時に直す(executor が Phase 4 だけ替えると Phase 5 が必ず落ちる)。(b) は Global Constraints の「rika-chan に残る `doc-ops` の言及は frontmatter の hook だけ」と owner の said#2「rikachanにそもそも書かない」を破るので、plan 階の選択ではない ── これは frame の問い(outcome と constraint が変わる)なので、owner へは「grill に戻す必要がある」と添えて返す。

**When it does not work**: **hook が一度も発火しない**場合、まず workspace trust を疑う ── Claude Code の hook 文書(https://code.claude.com/docs/en/hooks)は frontmatter の hook に ついて 「Frontmatter hooks follow workspace trust rules—they run after you accept the workspace trust dialog」と定めている。信頼していない workspace では、`hooks:` が正しく 書けていても hook は走らず、`skillctl validate` も `HOOKS-DECLARED` も緑のまま通る(どちらも file の中身しか見ていないため)── **この2つが緑で probe だけが無反応**、が可視条件。その場合は計画の穴ではないので、workspace を信頼してから probe を やり直す。信頼したのに無反応なら、下の `matcher` の道へ進む。この条件は Phase 5 の 観測1・観測2にもそのまま効く ── marker も拒否 log も hook の産物なので、信頼していない workspace で観測すると、機構が正しくても両方とも空になる。gate が毎 tool 呼び出しで走るのは異常ではなく**文書どおり**である ── exit 2 で塞いだ走行は `once` の言う「successful run」ではないので hook は外れず、doc-ops を通すまで拒み続ける(Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**)。marker が置かれたあとは gate が即 exit 0 を返し、その成功で hook が外れる。`mark_ran.py` 側も冪等なので、`once` の挙動が文書と違った場合(可視条件: probe で、通したあとの hook が次の tool 呼び出しでも走る)も害は無い ── `once` に依存せず script が冪等であることで吸収する。`matcher: "*"` が受け付けられない場合(可視条件: `skillctl validate` ではなく実測 probe で、`*` を置いた hook が1度も発火しない)は、ここで**止めて owner に返す** ── `matcher: "Bash"` に落とすのは Phase 4 の Produces(「最初の tool 呼び出しが拒まれる」)と done_criteria 例2(「最初の**一手**で拒まれる」)をどちらも弱める変更で、executor が黙って選んでよい範囲を越える。Escalation の (a)(b) と同じ形で、次の2案と可視条件を添えて owner へ返す: (c) matcher を rika-chan が実際に最初に呼ぶ tool 名に固定する(可視条件: probe で `Bash` の名指しなら発火する。代償: 最初の一手が Read の走行では素通りする)、(d) matcher 行を tool 名ごとに複数並べて全 tool を覆う(可視条件: probe で名指し matcher を複数宣言でき、どれも発火する)。`$HOME/.claude/skills/...` が解決しない場合(可視条件: probe で hook は発火するのに command が `No such file or directory` で落ちる)は、**止めて owner に返す** ── `hooks:` block は Global Constraints の「逐語で固定した文言」で、`HOOKS-DECLARED` がそれを1字単位で照合している。直すには計画側の `want` も同時に変えることになり、計画が自分を検証できなくなる。返すときに候補を1つ添える: command を `skillctl.py install` が張る symlink の実体 path(`skills/doc-ops/...` の絶対 path)にする案。probe の出力は `_dev/plan/doc-ops-skill.observed.md` に1行残してから返す。hook が exit 2 を返しても Claude Code が止めない場合は、gate の役割を果たせていないので Escalation の (a)(b) と同じ穴として owner へ返す。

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
- create: `_dev/plan/doc-ops-skill.subs.py`(下の Validation block の `OLDP =` 行から `SUBS` の閉じ `]` までをそのまま写した file。手順1が読み、`SUBS-EXACT` が block の表と突き合わせる)
- create: `docs/decisions/units/d-ah-<clock>.md`(1件)
- create: `docs/decisions/relations/r-ah-<clock>.md`(1件、`supersedes` → `d-ah-20260918-004`)
- create/modify: `_dev/plan/doc-ops-skill.observed.md`(**Phase 2・4 が既に作っている場合がある** ── Global Constraints の1番の道を通った Phase 2 の行と、Phase 4 の `foreign skill` 行が入っている。上書きせず、3節を**末尾に追記**する)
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
# SUBS は下の Validation block と 1 字も違わない同じ表。片方を直したら両方直す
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

`_dev/plan/doc-ops-skill.subs.py` は Phase 0 の Targets には無い ── この Phase が下の Validation block の `OLDP` 〜 `SUBS` を**そのまま写して**作り、同じ commit に入れる(Targets に載せてある)。写し違いは `SUBS-EXACT` が `SUBS` と `OLDP` の値そのものを比べて捕まえ、写した範囲が正しいことは同じ検査が AST で見る ── この file は `exec` されるので、表のほかに実行される文が1つでも在れば赤 ── module の本体が単純な名前への代入だけからなり(写す範囲に在るのは `OLDP` `NEWP` `DS` `SR` `SC` `DG` `WK` `SUBS` の8つ。数は固定しない)、どの代入の値も何かを呼ばないこと、そして `OLDP` と `SUBS` が在ること。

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

- decisions unit を1件、`python3 scripts/new_decision.py unit` で書く(英語、本文は stdin、`id` 行と title 行は書かない)。必須 field は `question choice rejected unknown-then retrigger provenance`(`id` は script が書く)。`question` は**逐語で**「Where should the six governance roles live, now that rika-chan carries them and global CLAUDE.md defines them?」── 下の Validation がこの文字列と完全一致で新 record を名指すので、1字変えると特定に失敗する。`now that` 以下は決定**前**の現状(これから変える側)を述べる節であって、決定内容ではない。決定は `choice` が持つ。`choice` は doc-ops への移設と global の引き金1行と rika-chan の hook ── この3つは**逐語で**次の3句を含めて書く: `the six governance roles move to skills/doc-ops`、`harness/global/CLAUDE.md keeps only the trigger line`、`rika-chan keeps only the frontmatter hook`。3つの場所を名指すだけでは決定の**向き**が決まらない(「global と rika-chan に残し、doc-ops は採らない」と書いた choice も同じ3語を含む)ので、下の Validation はこの3句を1つずつ当てる。句の前後に自分の文を足すのは自由。`rejected` はこの plan の「採らなかった案」から3つ。`unknown-then` には skill frontmatter hook の挙動がこの repo で初採用であること。`retrigger` は「Claude Code の skill hook 仕様が変わる」「rika-chan が6役を見る必要が再び出る」。`provenance` は `model=claude-opus-5[1m]` と この plan の path と grill の state slug を含む1行。`_dev/plan/doc-ops-skill.observed.md` に `phase 2: owner ruling kept at <path> :: <逐語>` の行が在れば、その `<path>` を unit の本文のどこかで名指し、owner 裁定としてそのまま残したことを1行書く ── Phase 2 はそれを surface する先をこの unit と決めている。行が無ければ書かない(通らなかった道について書かせない)。unit も relation も、field の中身まで全部英語で書く ── `LEDGER-GREW` が両 file の全行を走査して、かな・カナ・漢字が1字でも在れば赤にする(Language policy)。`confirmation` は Phase 0〜4 の Validation が出した label を**全部**並べる ── 重複を畳んだ36個ちょうど: `PRECONDITION-CLEAN`・`CLEAN`・`SELFTEST-1-OK`・`SELFTEST-2-OK`・`CHECK-OK`・`BASELINE-OK`・`RECORDS-OK`・`TODO-PLANTED`・`BYTE-IDENTICAL-4`・`EXTRACTS-VERBATIM`・`SKILLMD-OK`・`REGISTRY-OK`・`VALIDATE-OK`・`HOOKS-TEST-HOOKS`・`HOOKS-TEST-UNEXPECTED`・`HOOKS-TEST-OTHER`・`SKILLCTL-TESTS-OK`・`RIKA-CLEAN`・`REPOSHAPE-EXACT`・`STEPS-RENUMBERED`・`CODE-UNCHANGED`・`NO-COLLATERAL`・`TESTS-OK`・`TRIGGER-EXACT`・`NO-ROLE-NAMES`・`NO-RIKA-MENTION`・`GLOBAL-SHAPE-OK`・`RENDER-OK`・`BUDGET-OK`・`RENDER-TESTS-OK`・`MECHANISM-OBSERVED`・`HOOKS-DECLARED`・`HOTPATH-MARK`・`RIKA-VOCAB-OK`・`SKILLS-DELTA-DOC-OPS`・`VALIDATE-ALL-OK`。下の Validation は `confirmation` を `[A-Z][A-Z0-9-]+` で token に割り、その集合が**この36個ちょうど**であることを見る ── 足りなければ赤、余分な全大文字語が1つでも在れば赤(部分集合で見ると、書き落とした `confirmation` も、`FAKE-PROOF` のような在りもしない label を足した `confirmation` も通る)。だから `confirmation` には label 以外の全大文字語を書かない ── 役を語りたいときは小文字で `todo`・`status` と書く。**この Phase の Validation が出す12個(`SUBS-EXACT`・`NO-LIVE-OLD-PATH`・`DOCOPS-SELF-CONTAINED`・`WALKER-STILL-OK`・`RIKA-CLEAN-FINAL`・`GLOBAL-SHAPE-FINAL`・`SYMLINK-OK`・`LEDGER-GREW`・`OBSERVED`・`COMMITS-OK`・`LEDGER-OK`・`FINAL-CHECK-OK`)も当然書かない** ── まだ走っていないし、書けばその Validation が自分の出力を検証することになる。書いてあれば余分として赤になる。Phase 5 の最後の1つを `CHECK-OK` ではなく `FINAL-CHECK-OK` と呼ぶのは、Phase 0 の `CHECK-OK`(必須)と名前が衝突して「必須かつ禁止」になるのを避けるため。
- relation を1件、`python3 scripts/new_decision.py relation` で書く: `subject` = 新 unit の id、`type: supersedes`、`object: d-ah-20260918-004`、`provenance` は unit と同じ形式。
- `docs/TODO.md` の Active から、Phase 0 が置いた `- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill.` の行を取り除く(完了したので decisions へ移った)。これが done_criteria 例1の「todo の完了行が片づく」の実体。
- `docs/STATUS.md` に1段落追記(この作業の現況)。**英語で書く** ── global の Language policy が governance ledger を英語と決めており、STATUS はその1つ(この file は現に全文が英語)。段落は `doc-ops` を名指し、空白を除いて 80 字以上書く。下の `SUBS-EXACT` が、挿入 block が空でないこと・`doc-ops` を含むこと・80 字以上あること・仮名や漢字が無いことを見る ── 「1段落足した」だけでは 空行1本でも通ってしまう。

**4. done_criteria を観測する。** `_dev/plan/doc-ops-skill.observed.md` に、次の**3節**をこの見出しで書く。`- marker:` `- unit:` `- relation:` `- session:` の各行は **path(または id)だけ**で終える(`- session:` は観測2と観測3がそれぞれ1本ずつ持つ) ── 下の `OBSERVED` はこの4行を `^- <key>:[ \t]*(.+?)[ \t]*$` で読むので、行末に註を足すとそれが path の一部として読まれる(空白を含む path が在りうるので、値は行末まで取る ── 行末の空白だけは落とす)。`- marker:` に書くのは `mark_ran.py` がこの走行で落とした file の絶対 path。**観測2を採る前に** `readlink ~/.claude/skills/rika-chan` を読み、この repo の `skills/rika-chan` を指していることを確かめる ── 指していなければ拒まれるのは Phase 4 が gate を足していない古い複製で、観測にならない(可視条件: symlink でない、または別の実体を指す)。その場合は `python3 scripts/skillctl.py install rika-chan --replace` を走らせてから観測する:

```markdown
## observation 1: a decision routed by doc-ops
- marker: ~/.local/state/agent-harness/doc-ops/<session>.ran
- unit: docs/decisions/units/d-ah-<clock>.md
- relation: docs/decisions/relations/r-ah-<clock>.md
- todo: <`git diff -- docs/TODO.md` の出力をそのまま貼る。`-- P1: Move the six governance roles` で始まる削除行を含むこと>

## observation 2: rika-chan refused without doc-ops
- session: <その session の識別子(gate が stdin から読むのと同じ値)>
<新しい session で /rika-chan を doc-ops を通さずに起動したときの、最初の一手が拒まれた出力をそのまま貼る。`run the doc-ops skill first` の文字列を含むこと>

## observation 3: rika-chan ran clean after doc-ops
- session: <観測1の marker が名指すのと同じ session の識別子>
<doc-ops を通してから同じ session で /rika-chan を走らせたときの返りを、**連続した1続きのまま逐語で**貼る(要約も、飛ばしての継ぎ接ぎも不可 ── 下の検査は transcript との部分文字列一致で見るので、継ぐと当たらない)。6役の語を1つも含まないこと。`- session:` 行を除いて、空白を除いた字数が200以上>
```

観測1が **marker file の path** を含むのは、「記録が変わった」ことと「doc-ops を**使って**変えた」ことが別の主張だから ── unit と relation と TODO の差分だけでは、手で書いても同じものが出る。marker は Phase 4 の `mark_ran.py` が hook から落とす file で、doc-ops が起動しなければ存在しない。下の Validation はこの path を読み取り、`~/.local/state/agent-harness/doc-ops/<session>.ran` の形であることと、**mtime がこの作業の窓の中にある**ことを見る ── `skills/rika-chan/SKILL.md` を最後に触った commit(= Phase 4 の commit)より新しく、新 unit の id が示す書込時刻より60秒以上は新しくない。窓の下端に file の mtime ではなく commit の時刻を使うのは、checkout も rebase も作業 tree の mtime をその時刻に書き換えるから ── mtime で測ると、branch を切り替えただけで古い marker が新しく見え、逆に正しい marker が古く見える。上限を0にしないのは、marker を落とすのが PostToolUse hook で、unit を書いたその tool 呼び出しの**あと**に発火しうるため。加えて、marker の名前(= session id)で `~/.claude/projects/*/<id>.jsonl` が1本引けることと、**その transcript の中で doc-ops が実際に起動されている**ことを見る ── 起動の形は2つ在り、どちらも実測した: owner が打つ `/doc-ops` は `type` が `user` の行に `<command-name>/doc-ops</command-name>` として残り(この機械の transcript 全体で 369件、うち `/rika-chan` が13件)、model が呼ぶ場合は `type` が `assistant` の行に `{"type": "tool_use", "name": "Skill", "input": {"skill": "doc-ops"}}` として残る。file が在るだけの検査では、実在する session の名前で marker を手で置けば path の形も mtime も窓も満たせてしまう。起動の時刻は transcript に在るので、順序も見る ── その marker を落とした起動(marker の時刻以前で最新の起動)が、**新 unit の id が示す書込時刻**より前であること ── unit の側に mtime を使わないのは、走行中に別 session が checkout・rebase すれば作業 tree の mtime が書き換わり、順序が逆に見えるから。id(`d-ah-YYYYMMDD-HHMMSS`)は `new_decision.py` が書込時の時計から作る**中身**なので、file を動かしても変わらない。marker の側は `~/.local/state/` に在って git の管理外なので mtime でよい。session の中で最古の起動と比べると、古い起動が1本在るだけで「記録を手で書いたあとに通した」形が素通りするので、比べる相手はこの1本に取る。**この検査が決めないこと**: 記録の**中身**を doc-ops が書いたかどうかは決まらない ── 押さえているのは、古い session の marker を貼る・存在しない session を名乗る・doc-ops を一度も起動していない session の名前を使う・記録を書いたあとに起動する、の4つ。**`docs/TODO.md` の行が消えた順序も決まらない** ── 例1は「skill を使うと unit が落ち、todo の完了行が片づく」だが、機械が見るのは最終状態(HEAD と tree のどちらにもその行が無いこと)だけで、起動より**前**に消した走行も通る。unit と違って `docs/TODO.md` には id のような書込時刻が中身に無く、残るのは mtime だけ ── そして mtime は checkout と rebase で動くので(`unit_written()` の註)、順序の根拠にならない。unit の側は id で順序が決まるので、例1の2つの成果のうち**片方は順序まで、片方は最終状態まで**が機械の判定範囲。TODO の行を先に消してから doc-ops を通すのは、hot path の指示に反するが検査は通る。

観測3は outcome の例「rikachan を走らせても6役の話が1行も出ない」を直接見る。観測1・2だけでは、**拒まれない**走行が実際に何を喋るかを誰も見ていない ── Phase 2 の静的走査は file の中身を見るだけで、走行の**返り**は見ていない。

観測2と3は別 session を要する。他のすべてを終えてから owner に依頼する(Escalation 参照)。**どちらも Claude Code の session で行う** ── 観測2が読む transcript は `~/.claude/projects/*/<id>.jsonl` で、gate は Claude Code の skill frontmatter hook。codex 面(`~/.agents/skills/rika-chan`)での起動はこの計画の観測範囲外で、そこで拒まれることは主張しない(Phase 4 の Produces と「採らなかった案」を見ること)。観測2は貼り付け text なので、それだけでは「本当に拒まれた」ことの機械証拠にならない ── Phase 4 の gate script が拒否のたびに `~/.local/state/agent-harness/doc-ops/refusals.log` へ1行追記するので、下の Validation は**その session の entry を読んで**5つを見る: (a) `<ISO8601 UTC> session=<id> tool=<..> seq=<n>` の形の行がその session について在り、(b) そのうち少なくとも1つが Phase 4 の commit より新しく、(c) その新しい行に `seq=1` が在り、(d) その `seq=1` の行が `tool=-` ではない ── `-` は payload が tool を名指さなかった証で、gate script に手で JSON を流したときの姿だから、hook 経由の拒否なら呼ばれた tool の名前が載っている、(e) その session id で transcript(`~/.claude/projects/*/<id>.jsonl`)が1本引ける。mtime だけを見ると、空の log や `touch` しただけの log が通る ── 実際に entry を parse する。`seq=1` は log の**中で**最初というだけで、それだけでは「rika-chan の最初の一手」にならない ── gate が5手目で初めて発火しても seq は1になる。実体は transcript で数える: rika-chan の起動と その拒否の**間**にある tool 呼び出しが1手以下であること(拒まれた呼び出しそのものが transcript に残るかは実測できていない ── deny する hook がまだ無いため ── ので、残らない場合の0手と残る場合の1手の両方を許し、2手以上を赤にする。1手を許しても「1手目が通って2手目が拒まれた」形は入り込まない ── hook は `matcher: "*"` と `once: true` で逐語に固定してあり、1手目を通したなら2手目にはもう走らないので拒否 entry が生まれないから)。gate はその session で doc-ops を通すまで毎 tool 呼び出しで走る ── exit 2 は `once` の言う「successful run」ではないので hook が外れないため(Claude Code の hook 文書(https://code.claude.com/docs/en/hooks の Common fields)が `once` をこう定めている ── **If `true`, Claude Code removes the hook after its first successful run. A run that fails, blocks with exit code 2, or times out leaves the hook in place, so it runs again on the next matching event. Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter**)。だから log の行はその session で複数本になりうる。観測2が要求するのは `seq=1` の行が**在る**ことで、それが唯一の行であることではない。加えて、その session に marker(`<id>.ran`)が**無い**ことと、transcript でも doc-ops を一度も起動していないことを見る ── marker は消せるが起動は残る。さらに、その session の transcript で `doc_ops_gate.py` を shell から打っていないことも見る ── log の行を書くのは gate script 自身なので、同じ session で手で叩いていれば hook 由来と見分けられない。**この検査が決めないこと**: 別 session・別端末から script を叩いて行を作った場合までは見えない ── log は判定される側が動かせる file なので、そこから先は観測を書く側の誠実さに委ねる。機械が決めるのは「rika-chan を起動し、doc-ops を一度も起動せず、その起動より後に `seq=1` の拒否行を持つ session が実在する」ところまで。

観測3も同じ形で裏を取る。字数では「走行の返りかどうか」は決まらないので、見るのは**観測1の marker が名指す session** ── その session に marker が在り(doc-ops を通した)、その session について refusals.log に entry が1つも無い(一度も拒まれていない)こと。貼り付け本文については、空でないこと・6役の語を含まないこと(役の**名前**は、大小も行も問わず**別々の2語**が在れば赤。1語は普通の英語として通し、path や file 名の中の語は数えない)・`- session:` 行を除いた部分が空白を除いて200字以上あること・観測3自身が `- session:` で観測1の marker と**同じ session** を名乗っていること・その session の transcript で rika-chan が実際に起動されていること・そして**貼り付けた text が、rika-chan 起動より後の どれか1つの発話の中に 連続した逐語として在ること**(両側の空白を畳んだ部分文字列。発話をまたいで継いだものは当たらない)を見る。加えて、起動より後の発話**すべて**を6役語彙で走査し、同じ発話ごとに役の**名前**の並べ方も見る ── 貼り付けだけを見ると、汚い返りのあとに無関係なきれいな発話を貼れば通るから。役名の判定は2本立てで、(a) 同じ行に別々の2語が**20字以内で隣り合う**なら大小を問わず赤(実測した語の距離は、列挙が `Todo and Status`=9、`It routes to TODO, STATUS, decisions and archive.`=6/8/14 なのに対し、役の話ではない `the status of the sweep is clean and the archive is old`=37)、(b) text 全体で**役の綴りのまま**(`TODO`/`STATUS` は大文字、残り4つは小文字)の別々の2語が在れば赤 ── (a) で大小を問わないのは `Todo and Status` の形を落とすため、(b) で問うのは `status` という普通の英語1語で長い返りが赤にならないようにするため。字数の下限が要るのは、空でないだけの検査は2字で通るから ── 実際に `ok` の2字がこの検査を通った。字数だけでは足りないのは、条件を満たす 200字を書けばそれで通るから ── 貼り付けが**その走行の返り**であることは、transcript と突き合わせて初めて決まる。**この検査が決めないこと**: 貼られたのが走行の**全文**かどうかは決まらない ── 1つの発話の中で連続してさえいれば抜粋でも通る。機械が足すのは「その text をその session が rika-chan 起動後に一続きで喋り、その後の発話のどれも6役語彙を持たない」ところまで。

**Acceptance**: この Phase が書き換えた file が、HEAD の姿に `SUBS` 表(21 entry・25置換・10 file)を当てたものと 1 byte 違わない ── `docs/STATUS.md` だけは1段落の挿入を許し(挿入は1箇所だけ、挿入 block は空でなく、`doc-ops` を名指し、空白を除いて80字以上で、ASCII の外の字母を持たない)、表の外の file が変わっていたら `observed.md` の `phase 5: added ...` 行が無い限り赤。`docs/decisions/` と `docs/archive/` は prefix ごと免除せず、HEAD に在った record の変更を赤にする(append-only)。`_dev/plan/doc-ops-skill.observed.md` も同じく追記だけ ── HEAD の姿がそのまま頭に残っていること。`docs/TODO.md` は HEAD から Phase 0 の1行だけが消えた姿(行 diff がちょうど1つの delete で、消えた行がその1行)。凍結記録(`docs/decisions/units/`、日付 prose、`docs/archive/`、`_dev/plan/`)を除く、git が見せる file(追跡済み + 未追跡で無視対象でないもの)の中に、旧 path `harness/global/reference/doc-governance-detail.md` を指す行が0。doc-ops の reference/ が `rika-chan` も `global CLAUDE.md` も名指さない(上の 22行・25置換を当てた結果。共有する検出表を repo 相対で指す3箇所だけは例外で、その例外も「許した文字列を取り除いた残り」で再検査する)。移した `check_six_roles.py` の `--self-test` が `ok` のまま。`~/.claude/skills/{doc-ops,rika-chan}` と `~/.agents/skills/{doc-ops,rika-chan}` の4本が どれも この repo の同名 directory へ 解決する(rika-chan 側も見るのは、gate を足したのが repo の正本だけだから ── 複製が配られていれば 観測2は Phase 4 の成果を観測していない)。基線に無い record のうち、この plan の問いを**逐語で持つ** unit がちょうど1件 ── 名指しは問いだけで行い、`choice` は絞り込みに使わない(使うと、同じ問いを引いた2件目が「条件に合わない」として note に落ち、1件のまま緑になる。問いは計画が逐語で固定した1本なので、2件在ることは別件ではなく重複)── その1件について `choice` が3面を名指し計画の3句を逐語で持つこと、その unit を `subject` に持つ relation がちょうど1件(それ以外の新規 record は別 session のものとして stderr に note を出すだけで赤にしない ── 逐語一致で名指しているので取り違えは起きない)、消えた record は無く、新 unit の `question` field がこの plan の問いと逐語一致し `choice` が doc-ops を名指し `confirmation` field の全大文字語が Phase 0〜4 の label 36個と**過不足なく一致**し、新 unit と新 relation の全行が ASCII の外の字母を持たず、新 relation の `type`/`object`/`subject` が `supersedes` / `d-ah-20260918-004` / 新 unit id。`check_decision_records.py` が通る。Phase 0 が基線 file を足した commit から HEAD までのうち**この計画の Targets を触る** commit の subject が全部 `<type>(doc-ops): <what> (phase N)` の形で ASCII の外の字母を持たず、`(phase 0)` から `(phase 4)` が**1本ずつ**在る(Targets を触らない commit は 別 session のものとして素通し ── その「Targets」は6 Phase の Targets の和で、他 session が日次で追記する `docs/TODO.md` と `docs/decisions/units|relations/` だけを外してある。触る外来 commit は `observed.md` の `phase 5: commit <sha> is another session's :: <subject 逐語>` **行**でだけ免除 ── 行として当て、引用した subject が実物と1字でも違えば免除は効かず、自分の commit を免除すればその Phase の tag が欠けて赤になる)。この Phase の commit を打ったあと、同じ判定を単体で走らせた `COMMITS-FINAL-OK` が緑 ── そちらは `(phase 0)` から `(phase 5)` が1本ずつ。TODO から Phase 0 の行が消えている。grok-ops と herdr-ops の tree が基線と1 byte 違わない。観測 file が3節を持ち(各見出しが本文行ではなく見出し行として、file 全体にちょうど1本)、observation 1 が `<state>/<session>.ran` の形で窓の中の marker(**Phase 4 の commit** より新しく ── file の mtime は checkout と rebase で動くので使わない ── 新 unit の id が示す書込時刻より60秒以上は新しくなく、30分以上は古くない)と**新規と判定されたその unit・relation**を名指し、その marker の名前で transcript(`~/.claude/projects/*/<id>.jsonl`)が**ちょうど1本**引ける(0本は裏が無い、2本以上はどの走行か決まらない ── どちらも赤)。その transcript の中で doc-ops が実際に起動されており(`<command-name>/doc-ops</command-name>` か `Skill` tool_use。どちらの形も実測済み)、その起動が**新 unit の id が示す書込時刻**より前である(marker の時刻だけでは、手で書いた記録の直後に doc-ops を通した順序が通る。unit の側に mtime を使わないのは、走行中に別 session が checkout すれば作業 tree の mtime が動くから ── id は `new_decision.py` が書込時の時計から作る中身で、file を動かしても変わらない)。observation 2 が session を名指し、その session でも transcript がちょうど1本引け、refusals.log entry が Phase 4 の commit より新しく `seq=1` を含み、その `seq=1` の行が `tool=-` ではなく(`-` は gate script に手で JSON を流したときの姿)、その transcript で rika-chan が実際に起動されていて その起動より拒否が古くなく、起動と拒否の間の tool 呼び出しが1手以下(= 最初の一手)で、その session に marker が無く transcript でも doc-ops を一度も起動しておらず、shell から `doc_ops_gate.py` を打った跡も無い。observation 3 が `- session:` で観測1と同じ session を名乗り、本文が6役の語を含まず(役の**名前**は、大小も行も問わず**別々の2語**が在れば赤。1語は普通の英語として通し、path や file 名の中の語 ── `docs/archive/`、`TODO.md`、`docs/STATUS.md` ── は数えない)、`- session:` 行を除いた貼り付けが空白を除いて200字以上あり、その session の transcript で rika-chan が起動されていて、**貼り付けが rika-chan 起動より後の どれか1つの発話の中に 連続した部分文字列として在り**(両側とも空白を畳んで照合。発話をまたいだ継ぎ接ぎは当たらない。全文かどうかは決まらない ── 一続きの抜粋でも通る)、起動より後の発話のどれも6役語彙を持たず 同じ役名の判定にも当たらず、観測1の session に拒否 entry が1つも無い。`scripts/check.py` が緑。

**Validation**: Phase 0〜4 と同じく1つの python process にまとめる。

```bash
cd ~/harness/agent-harness
python3 - <<'PY'
import ast, datetime, difflib, hashlib, json, os, pathlib, re, subprocess, sys

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]

def unit_written(path):
    """新 unit が**書かれた**時刻(UTC)。file の mtime は使わない ── checkout も rebase も
    作業 tree の mtime をその時刻に書き換えるので、走行中に別 session が branch を触れば、
    記録を手で書いてから doc-ops を通した順序が「通した後に書いた」に見える。id は
    `new_decision.py` が書込時の時計から作る**中身**で(`allocate()`: `f"{prefix}{stamp:%Y%m%d-%H%M%S}"`、
    `stamp` は `datetime.now()`)、file を動かしても checkout しても変わらない。
    同じ秒に別の record が在ると `allocate()` は空く秒まで最大120秒ぶん進めるので、
    この時刻は実際の書込より**遅れる**ことはあっても早まることはない ── 下で使う
    向き(「起動がこれより後なら赤」「marker がこれより60秒以上新しければ赤」)では
    どちらも赤を出しにくくなる側の誤差なので、偽の赤は出ない。
    時計は local な naive 時刻なので、この機械の tz で aware にしてから UTC に直す。"""
    m = re.search(r"(\d{8})-(\d{6})$", pathlib.Path(path).stem)
    if not m:
        return None
    naive = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    return naive.astimezone(datetime.timezone.utc)

def nonenglish(s):
    """英語でない**字**を返す。Language policy が英語と定める面の判定はこれ1本で行う。
    CJK だけを弾く検査だと、accent 付きの仏語も Cyrillic も英語として通る ──
    `feat(doc-ops): deplacer les regles` の e に accent を付けた形で実測済み。
    **決めないこと**: 「英語である」ことは決めない。上の例から accent を外した
    `feat(doc-ops): deplacer les regles` は ASCII の字母だけなので、この関数は空を返す。
    言語の判定は決定不能なので塞がない ── この repo で現に起きるのは日本語混入で、
    それはここで捕まる。Global Constraints の1つ目に同じ限界を書いてある。
    見るのは ASCII の外の**文字**で、`—` `…` `→` `·` のような約物は弾かない
    (実測: docs/decisions/ の33 file が非 ASCII 約物を持ち、そのうち字母まで持つのは
    日本語が残る旧 file だけ ── Language policy は forward-only なのでそれで正しい)。
    Latin 字母で書かれた非英語は機械では分けられない ── そこはこの検査の外。"""
    return sorted({c for c in s if ord(c) > 127 and c.isalpha()})

ok, bad, reg = [], [], []
state = {}

# 新 record は「六役に触れる語が在るか」ではなく、この問い**そのもの**で名指す。
# 部分文字列では、同じ語を含む別の決定まで拾う。
QUESTION = ("Where should the six governance roles live, now that rika-chan carries them "
            "and global CLAUDE.md defines them?")
# `choice` が持つべき**向き**。3つの名前が在るだけでは向きは決まらない ── 「global
# CLAUDE.md と rika-chan に残し、doc-ops は採らない」と書いた choice も同じ3語を含む。
# だから答えの側も逐語で固定し、下の検査が3句とも当たることを見る。
CHOICE_MUST = ("the six governance roles move to skills/doc-ops",
               "harness/global/CLAUDE.md keeps only the trigger line",
               "rika-chan keeps only the frontmatter hook")
# この session の marker と refusals.log の置き場。観測1〜3がここしか見ない。
STATE = pathlib.Path.home() / ".local" / "state" / "agent-harness" / "doc-ops"
RLOG = STATE / "refusals.log"
# gate script の file 名。同じ session でこれを手で叩いていれば、log の行は hook 由来と
# 見分けられない ── 観測2はその跡を transcript の引数に探す。
GATE_BASENAME = "doc_ops_gate.py"

def label(name):
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['SUBS-EXACT', 'NO-LIVE-OLD-PATH', 'DOCOPS-SELF-CONTAINED',
        'WALKER-STILL-OK', 'RIKA-CLEAN-FINAL', 'GLOBAL-SHAPE-FINAL',
        'SYMLINK-OK', 'LEDGER-GREW',
        'OBSERVED', 'COMMITS-OK', 'LEDGER-OK', 'FINAL-CHECK-OK']

OLD = "harness/global/reference/doc-governance-detail.md"
BASE = "_dev/plan/doc-ops-skill.baseline.txt"
RECS = "_dev/plan/doc-ops-skill.baseline.records.txt"
OBS = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
OBSTEXT = OBS.read_text(encoding="utf-8") if OBS.is_file() else ""

# git が見せる file。--cached --others --exclude-standard にするのは、追跡済みだけを歩くと
# まだ commit されていない実 file を見落とすため(実測: この作業木では
# `skills/rika-chan/reference/repo-docs.md` が未追跡で、`git ls-files` 単独では出なかった)。
def listing(*paths):
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                          "--", *paths] if paths else
                         ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True).stdout
    return sorted({r.decode() for r in out.split(b"\0") if r})

OLDP = "harness/global/reference/doc-governance-detail.md"
NEWP = "skills/doc-ops/reference/doc-governance-detail.md"
DS = "skills/doc-ops/reference/doc-sync.md"
SR = "skills/doc-ops/reference/six-role-rules.md"
SC = "skills/doc-ops/reference/scaffold.md"
DG = "skills/doc-ops/reference/doc-governance-detail.md"
WK = "skills/doc-ops/reference/check_six_roles.py"

SUBS = [
    ("docs/decisions/README.md", OLDP, NEWP, 1),
    ("docs/decisions/relations/README.md", OLDP, NEWP, 1),
    ("scripts/check_decision_records.py", OLDP, NEWP, 1),
    ("skills/rika-chan/reference/runtime.md", OLDP, NEWP, 1),
    ("docs/STATUS.md", OLDP, NEWP, 1),

    (DS, "Loaded by rika-chan for the doc-sync pass, on the shared git scope from step 0.",
         "Loaded by doc-ops for the records pass, on the git scope the caller resolved.", 1),
    (DS, "Enacts the four-role governance defined in global CLAUDE.md,",
         "Enacts the governance defined in `reference/six-role-rules.md` and `reference/doc-governance-detail.md`,", 1),
    (DS, "repo-shape six-role detection (`check_six_roles.py`)",
         "the six-role walk (`reference/check_six_roles.py`)", 3),
    (DS, "`" + OLDP + "`", "`reference/doc-governance-detail.md`", 2),
    (DS, "## Compliance verdict (global CLAUDE.md 準拠判定)",
         "## Compliance verdict (準拠判定)", 1),
    (DS, "judge the four-role docs and the scope's output style against global CLAUDE.md",
         "judge the role docs and the scope's output style against `reference/six-role-rules.md`", 1),
    (DS, "reference/detectors.md", "skills/rika-chan/reference/detectors.md", 2),
    (DS, "sh detect.sh", "sh skills/rika-chan/reference/detect.sh", 1),

    (SR, "lives here, not in doc-sync and not in SKILL.md",
         "lives here, not in `doc-sync.md` and not in SKILL.md", 1),
    (SR, "A detection error or inability fails the rika-chan run (BLOCKED)",
         "A detection error or inability fails the calling run (BLOCKED)", 1),
    (SR, "The class list is `" + OLDP + "` section",
         "The class list is `reference/doc-governance-detail.md` section", 1),

    (SC, "## 1. Working-doc governance: scaffold the four roles (per global guidance; do not redefine them here)",
         "## Working-doc governance: scaffold the four roles (per `reference/doc-governance-detail.md`; do not redefine them here)", 1),
    (SC, "Do not duplicate the governance definitions that live in global CLAUDE.md: enact them.",
         "Do not duplicate the governance definitions that live in `reference/doc-governance-detail.md` and `reference/six-role-rules.md`: enact them.", 1),
    (SC, "global guidance and `" + OLDP + "`", "`reference/doc-governance-detail.md`", 1),

    (DG, "Detail of the walk: rika-chan six-role detection in `skills/rika-chan/reference/repo-shape.md` (Six-role detection) and `skills/rika-chan/reference/check_six_roles.py`.",
         "Detail of the walk: `reference/six-role-rules.md` and the walker `reference/check_six_roles.py`.", 1),

    (WK, '"""Six-role detection for the rika-chan repo-shape pass.',
         '"""Six-role detection for the doc-ops records pass.', 1),
]

@label("SUBS-EXACT")
def _():
    # 「表に載った置換**だけ**が起きた」ことを見る。out_of_scope「置き場所を動かすだけ」は
    # 語の不在だけでは担保できない ── 規則・閾値・手順・判定の文言を書き換えても、
    # 旧 path が消えてさえいれば `NO-LIVE-OLD-PATH` は緑になる。
    # HEAD(Phase 4 の commit)の姿に表を当て直した結果が、いまの作業木と 1 byte 違わないこと。
    out = []
    if OLDP != OLD:
        out.append(f"the table's OLDP ({OLDP}) is not the old path this phase erases ({OLD})")
    if (len(SUBS), sum(n for *_, n in SUBS), len({s[0] for s in SUBS})) != (21, 25, 10):
        out.append(f"the SUBS table is {len(SUBS)} entries / {sum(n for *_, n in SUBS)} replacements / "
                   f"{len({s[0] for s in SUBS})} files, but this plan fixes 21 / 25 / 10")
    # 手順1が写した file が、この block の表と一致すること(写し違いをここで止める)。
    copied = {}
    try:
        exec(pathlib.Path("_dev/plan/doc-ops-skill.subs.py").read_text(encoding="utf-8"), copied)
    except Exception as exc:
        out.append(f"_dev/plan/doc-ops-skill.subs.py does not load: {type(exc).__name__}: {exc}")
    else:
        if copied.get("SUBS") != SUBS:
            out.append("_dev/plan/doc-ops-skill.subs.py is not the same table as this block")
        if copied.get("OLDP") != OLDP:
            out.append(f"_dev/plan/doc-ops-skill.subs.py has OLDP={copied.get('OLDP')!r}, "
                       f"this block has {OLDP!r}")
    # 値だけを比べると、同じ表に加えて**実行される文**を書いた file が通る ── この file は
    # 上で `exec` される。手順1が言っているのは「`OLDP =` 行から `SUBS` の閉じ `]` までを
    # そのまま写す」で、その範囲に在るのは単純な名前への代入だけ(この計画を書いた時点で
    # 8つ ── `OLDP` `NEWP` `DS` `SR` `SC` `DG` `WK` `SUBS`)。数は固定しない ── 表を
    # 育てたときに false red になるだけで、危ないのは**代入以外の文**と、値の中で何かを
    # **呼ぶ**式だから、見るのはそこ。
    try:
        body = ast.parse(pathlib.Path("_dev/plan/doc-ops-skill.subs.py").read_text(encoding="utf-8")).body
    except Exception as exc:
        out.append(f"_dev/plan/doc-ops-skill.subs.py does not parse: {type(exc).__name__}: {exc}")
    else:
        names, wrong = [], []
        for s in body:
            if not (isinstance(s, ast.Assign) and len(s.targets) == 1
                    and isinstance(s.targets[0], ast.Name)):
                wrong.append(type(s).__name__)
                continue
            names.append(s.targets[0].id)
            if any(isinstance(q, (ast.Call, ast.Attribute, ast.Lambda, ast.Await))
                   for q in ast.walk(s.value)):
                wrong.append(f"{s.targets[0].id} = <an expression that calls something>")
        if wrong:
            out.append(f"_dev/plan/doc-ops-skill.subs.py is not the copied block alone: it carries "
                       f"{wrong}, which runs when this check loads the file. The copy is the "
                       "`OLDP =` line through the closing `]` of SUBS and nothing else")
        # `OLDP` と `SUBS` だけを見ると、残り6つを落とした file も、無関係な代入を
        # 足した file も通る ── Acceptance が言うのは「block をそのまま写した file」。
        # 写す範囲は逐語で決まっているので、名前の列も値も全部で比べる。
        WANT_NAMES = ["OLDP", "NEWP", "DS", "SR", "SC", "DG", "WK", "SUBS"]
        if names != WANT_NAMES:
            out.append(f"_dev/plan/doc-ops-skill.subs.py assigns {names}, but the copied block "
                       f"is exactly {WANT_NAMES} in that order")
        else:
            here = {"OLDP": OLDP, "NEWP": NEWP, "DS": DS, "SR": SR, "SC": SC,
                    "DG": DG, "WK": WK, "SUBS": SUBS}
            off = [k for k, v in here.items() if copied.get(k) != v]
            if off:
                out.append(f"_dev/plan/doc-ops-skill.subs.py differs from this block at {off}")
    # observed.md が名指した追加 path は、表の外の変更として許す(Global Constraints 1番の道)。
    # **この Phase の行だけ**を読む ── 他 Phase の行を全 file 免除に使わせない。
    # label は綴りまで当てる(`NO-LIVE-OLD-PATH` がこの Phase の唯一の見つけ方)。path も
    # 範囲で閉じる ── `NO-LIVE-OLD-PATH` は凍結記録(`FROZEN`)を走査しないので、そこの path を
    # 名指した行は偽。out_of_scope の lane は、この Phase の「When it does not work」が
    # **止めて owner に返す**と決めた先で、免除で通してよい先ではない。
    OOS = ("skills/grok-ops/", "skills/herdr-ops/",
           "contracts/grok-ops", "contracts/herdr-ops")
    FROZEN_P = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
                "docs/archive/", "_dev/plan/", ".worktrees/")
    # Phase 3 が形を固定した2 file も免除にしない ── そこに旧 path が生きているなら
    # Phase 3 の出力が間違っているということで、この Phase が手で直す話ではない。
    P3 = ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md")
    extra = {m.group(1) for m in
             re.finditer(r"(?m)^phase 5: added (.+) \(found by NO-LIVE-OLD-PATH\)$", OBSTEXT)
             if not m.group(1).startswith(OOS) and not m.group(1).startswith(FROZEN_P)
             and m.group(1) not in P3}
    tabled = {s[0] for s in SUBS}
    for path in sorted(tabled):
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{path}: cannot read it at HEAD ({r.stderr.strip()[:120]})"); continue
        was = r.stdout
        for q, old, new, n in SUBS:
            if q == path and was.count(old) != n:
                out.append(f"{path} at HEAD: {was.count(old)} occurrences of {old[:50]!r}, the table says {n}")
        want = was
        for q, old, new, n in SUBS:
            if q == path:
                want = want.replace(old, new)
        got = pathlib.Path(path).read_text(encoding="utf-8")
        if path == "docs/STATUS.md":
            # STATUS は手順3で1段落足す role なので byte 固定できない。部分文字列では
            # 前後に何を書いても通るので、行の diff で見る ── 許すのは **insert 1箇所だけ**。
            # 既存行の書き換えも削除も、2箇所以上の挿入も赤。この file の entry は日付順に
            # 並んでいないので(実測)、挿入位置は問わない。
            if OLD in got:
                out.append("docs/STATUS.md still names the old doc-governance-detail path")
            else:
                ops = [o for o in difflib.SequenceMatcher(
                           None, want.splitlines(True), got.splitlines(True)).get_opcodes()
                       if o[0] != "equal"]
                if len(ops) != 1 or ops[0][0] != "insert":
                    out.append("docs/STATUS.md is not its HEAD text (with the table applied) plus "
                               f"exactly one inserted block; the line diff is {ops}")
                else:
                    # global の Language policy は governance ledger を英語と決めている。
                    # STATUS はその1つ。見るのは追記した段落だけ ── 既存行は forward-only。
                    add = got.splitlines(True)[ops[0][3]:ops[0][4]]
                    # 「1箇所の挿入」だけでは中身を問えない ── 空行1本も、無関係な
                    # ASCII 1語も、CJK 検査を素通りする。手順3が求める段落かを見る。
                    solid = [l.strip() for l in add if l.strip()]
                    # 「1段落」は Acceptance の言葉。中の空行を捨てて中身だけを見ると、
                    # 空行で割った複数段落が1つの挿入として通る ── 挿入の**内側**に
                    # 空行が在るかを先に見る(前後の空行は挿入の位置合わせなので許す)。
                    inner = [i for i, l in enumerate(add) if not l.strip()]
                    first = next((i for i, l in enumerate(add) if l.strip()), None)
                    last = next((i for i in range(len(add) - 1, -1, -1) if add[i].strip()), None)
                    if first is not None and any(first < i < last for i in inner):
                        out.append("the block inserted into docs/STATUS.md has a blank line inside "
                                   "it, so it is more than one paragraph; step 3 adds exactly one")
                    # `replace(" ", "")` だと tab が字に数えられる ── 7字の `doc-ops` を
                    # tab 80本で埋めた段落が 87字として通るのを実測した。空白は space
                    # だけではないので `split()` で畳む。
                    chars = sum(len("".join(l.split())) for l in solid)
                    if not solid:
                        out.append("the block inserted into docs/STATUS.md is blank, so step 3's "
                                   "paragraph on where this work stands was not written")
                    elif not any("doc-ops" in l for l in solid):
                        out.append("the paragraph inserted into docs/STATUS.md never names 'doc-ops', "
                                   f"so it is not about this work: {solid[:3]}")
                    elif chars < 80:
                        out.append(f"the paragraph inserted into docs/STATUS.md is {chars} characters "
                                   "excluding whitespace, under the 80 this plan asks for")
                    foreign = [(l.rstrip("\n"), nonenglish(l)) for l in add if nonenglish(l)]
                    if foreign:
                        out.append("the paragraph added to docs/STATUS.md is not English, which the "
                                   "Language policy requires of a governance ledger (line, the "
                                   f"non-English letters in it): {foreign[:3]}")
            continue
        if got != want:
            k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
            out.append(f"{path} is not HEAD with exactly the table applied "
                       f"(first difference at byte {k}: got {got[k:k+60]!r} want {want[k:k+60]!r})")
    # 表にも observed.md にも無い file が、この Phase で書き換わっていないこと。
    # 追跡済みの変更**と**未追跡の新規の両方を集める ── `git diff` は未追跡を出さない(実測)。
    changed = set(zsplit(subprocess.run(["git", "diff", "-z", "--name-only", "HEAD"],
                                        capture_output=True, text=True).stdout))
    changed |= set(zsplit(subprocess.run(
        ["git", "ls-files", "-z", "--others", "--exclude-standard"],
        capture_output=True, text=True).stdout))
    MINE_DEV = {"_dev/plan/doc-ops-skill.observed.md", "_dev/plan/doc-ops-skill.subs.py"}
    OBSERVED = "_dev/plan/doc-ops-skill.observed.md"
    PLAN = "_dev/plan/doc-ops-skill.md"
    APPEND_ONLY = ("docs/decisions/", "docs/archive/")
    TODOLINE = ("- P1: Move the six governance roles out of rika-chan and "
                "global CLAUDE.md into a doc-ops skill.")

    def at_head(path):
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        return None if r.returncode else r.stdout

    for path in sorted(changed):
        if path == OBSERVED:
            # file ごと免除すると、Phase 1/2/4 が書いた観測を**消して**書き直しても通る
            # ── この Phase の検査はどれもこの file を読んで判断するので、それは
            # 判定の材料を走行中に作り直すのと同じ。追記だけで育つ台帳として見る。
            # (`subs.py` の方は `SUBS-EXACT` が値そのものを block と比べているので、
            #  そちらは MINE_DEV の素通しで足りる。)
            was = at_head(path)
            if was is not None and not pathlib.Path(path).read_text(
                    encoding="utf-8").startswith(was):
                out.append(f"{path} is an append-only record, but its text at HEAD is no "
                           "longer its opening: lines written in an earlier phase were "
                           "changed or removed")
            continue
        if path in tabled or path in MINE_DEV: continue
        if path.startswith(APPEND_ONLY):
            # prefix ごと免除すると、append-only の台帳を**書き換えて**も通ってしまう
            # ── `LEDGER-GREW` が見るのは消滅と新規だけで、既存 record の中身は見ない。
            # 新しく生えた record だけを許し、HEAD に在った record の変更は赤にする。
            if at_head(path) is not None:
                out.append(f"{path} is an append-only record that already existed at HEAD "
                           "and changed in this phase")
            continue
        if path == "docs/TODO.md":
            # 「消したのは Phase 0 が置いた1行だけ」を機械で見る ── file ごと免除すると、
            # 無関係な項目を消しても書き換えても通る。行の diff がちょうど1つの delete で、
            # 消えた行がその1行に一致すること。
            was = at_head(path)
            if was is None:
                out.append("docs/TODO.md is not readable at HEAD"); continue
            wl = was.splitlines(True)
            ops = [o for o in difflib.SequenceMatcher(
                       None, wl, pathlib.Path(path).read_text(encoding="utf-8").splitlines(True)
                   ).get_opcodes() if o[0] != "equal"]
            gone = [l.rstrip("\n") for l in wl[ops[0][1]:ops[0][2]]] if len(ops) == 1 else None
            if len(ops) != 1 or ops[0][0] != "delete" or gone != [TODOLINE]:
                out.append("docs/TODO.md is not HEAD minus exactly the one line Phase 0 planted; "
                           f"the line diff is {ops}")
            continue
        if path == PLAN:
            # `_dev/plan/` を prefix ごと免除すると、この禁止が検査から抜ける。
            out.append(f"{PLAN} changed during the run, which Global Constraints forbid "
                       "(a verbatim-fixed string that needs changing is a hole: stop and return to the owner)")
            continue
        if path.startswith("_dev/plan/"):
            out.append(f"{path} changed, but this phase owns only {sorted(MINE_DEV)} under _dev/plan/")
            continue
        if path in extra:
            # 「pointer だけ直した」という主張を機械で確かめる ── file 単位の免除にしない。
            r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
            if r.returncode:
                out.append(f"{path}: observed.md names it, but it is not readable at HEAD. "
                           "Phase 0 の `PRECONDITION-CLEAN` が通っている以上、走行開始時に "
                           "未追跡 file は無かったので、これは走行中に生まれた file ── "
                           "回復経路ではなく計画の穴。止めて owner に返す"); continue
            if pathlib.Path(path).read_text(encoding="utf-8") != r.stdout.replace(OLD, NEWP):
                out.append(f"{path}: observed.md names it, but it is not HEAD with only "
                           f"{OLD} rewritten to {NEWP}")
            continue
        out.append(f"{path} changed in this phase but is in neither the SUBS table nor a "
                   "'phase 5: added <path> (found by NO-LIVE-OLD-PATH)' line in observed.md")
    return out

@label("NO-LIVE-OLD-PATH")
def _():
    # grep -rn の出力 prefix は実装によって "./x" にも "x" にもなる(この環境の ugrep は "./" を落とす)
    # ので、`^\./docs/...` のような除外は黙って効かない ── 実測でそうなった。除外は prefix の完全一致で行う。
    # 下は append-only の記録と、この計画自身の下書き。書き換えないと Global Constraints が決めている。
    FROZEN = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
              "docs/archive/", "_dev/plan/", ".worktrees/")
    out = []
    for s in listing():
        if s.startswith(FROZEN): continue
        # 拡張子で絞らない ── Acceptance は「git が見せる file の中に0」と言っている。
        # 拡張子の無い file も、`.yml` も `.json` も含む。binary は下の decode で落ちる。
        q = pathlib.Path(s)
        if not q.is_file(): continue
        try: text = q.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        for i, line in enumerate(text.splitlines(), 1):
            if OLD in line:
                out.append(f"{s}:{i}: {line.strip()[:140]}")
    return out

@label("DOCOPS-SELF-CONTAINED")
def _():
    # 共有する検出表を repo 相対で指す行だけは rika-chan を名指してよい。
    # 許すのは「その文字列」であって「その行」ではない ── 許した部分を取り除いた残りを再検査する。
    SHARED = re.compile(r"skills/rika-chan/reference/detect(ors\.md|\.sh)")
    out = []
    # rglob。iterdir だけでは入れ子の file を見ない ── Acceptance は reference/ 全体を言う。
    for q in sorted(pathlib.Path("skills/doc-ops/reference").rglob("*")):
        if not q.is_file() or "/__pycache__/" in q.as_posix(): continue
        for i, line in enumerate(q.read_text(encoding="utf-8").splitlines(), 1):
            if OLD in line:
                out.append(f"{q.as_posix()}:{i}: the old doc-governance-detail path")
            if "global CLAUDE.md" in line:
                out.append(f"{q.as_posix()}:{i}: names global CLAUDE.md, which no longer defines the roles")
            rest = SHARED.sub("", line)
            if "rika-chan" in rest:
                out.append(f"{q.as_posix()}:{i}: names rika-chan outside the two shared-detector references")
    return out

@label("WALKER-STILL-OK")
def _():
    r = subprocess.run([sys.executable, "skills/doc-ops/reference/check_six_roles.py", "--self-test"],
                       capture_output=True, text=True)
    return [] if r.returncode == 0 and r.stdout.strip() == "ok" else \
           [f"rc={r.returncode} stdout={r.stdout.strip()!r}"]

# Phase 2 と Phase 3 が立てた状態を、**終わりにもう一度**見る。どちらも「その Phase で
# 判定して以後は再検査しない」と書いてあったが、この計画は走行中に別 session の commit が
# 入ることを許している(`COMMITS-OK` の免除の道)。許した以上、Phase 2 のあとに誰かが
# rika-chan へ6役の語を書き戻しても、Phase 3 のあとに誰かが global を触っても、
# **最後まで誰も気付かない**。outcome(「rikachan が6役を語らない」)と done_criteria
# (「global には引き金1行だけ」)は**終了時の**状態についての約束なので、終了時に見る。
@label("RIKA-CLEAN-FINAL")
def _():
    # Phase 2 の `RIKA-CLEAN` と同じ語彙・同じ除外規則。違うのは走る時点だけ。
    pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                     r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    RUL = "skills/rika-chan/reference/repo-rulings.md"
    allow = [(RUL, "Renaming the four-role directories to `docs/` is explicitly refused by "
                   "this repository.")]
    out = []
    # Phase 2 が観測 file で足した4つ目の除外は、ここでも効く ── 効かせないと、
    # Phase 2 を緑にした走行がこの検査で赤になる。上限も Phase 2 と同じ1件。
    added = [mo.group(2).strip() for mo in
             re.finditer(r"(?m)^phase 2: owner ruling kept at (.+?) :: (.+)$", OBSTEXT)
             if mo.group(1) == RUL]
    if len(added) > 1:
        out.append(f"observed.md adds {len(added)} owner-ruling exclusions; Phase 2 allows one")
    else:
        allow += [(RUL, x) for x in added]
    # 逐語の oracle は **Phase 0 の基線 commit**。`HEAD` にすると oracle が動く ──
    # Phase 2 のあとに入った免除済みの外来 commit が owner 裁定の行を書き換えていれば、
    # その書き換えた姿が `HEAD` に在るので「HEAD の行と逐語で一致」は必ず通り、
    # 「owner の言葉を書き換えていない」を誰も見ていないことになる。Phase 2 の
    # `RIKA-CLEAN` が `HEAD` を引けるのは、あれが自分の commit の**前**に走るからで、
    # そこでの `HEAD` は基線と同じものである。ここでは同じ commit を名指しで引く。
    r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                       capture_output=True, text=True)
    adds = r.stdout.split()
    if len(adds) != 1:
        return [f"{len(adds)} commits add {BASE}, expected 1, so the owner rulings have no "
                "fixed verbatim oracle and this check cannot be decided"]
    base_sha = adds[0]
    head_lines = {}
    for ap in {a[0] for a in allow}:
        r = subprocess.run(["git", "show", f"{base_sha}:{ap}"], capture_output=True, text=True)
        head_lines[ap] = r.stdout.splitlines() if r.returncode == 0 else None
    seen = set()
    for q in sorted(pathlib.Path("skills/rika-chan").rglob("*")):
        if not q.is_file(): continue
        s = q.as_posix()
        if "/__pycache__/" in s or s.startswith("skills/rika-chan/_dev/"): continue
        try: text = q.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        for i, line in enumerate(text.splitlines(), 1):
            if not pat.search(line): continue
            rest = line
            for a in allow:
                if a[0] == s and a[1] in rest:
                    seen.add(a)
                    hl = head_lines.get(a[0])
                    if hl is not None and line not in hl:
                        out.append(f"{s}:{i}: the allow-listed owner ruling is not the baseline "
                                   f"commit's line verbatim: {line.strip()[:120]}")
                    rest = rest.replace(a[1], "")
            if pat.search(rest):
                out.append(f"{s}:{i}: six-role vocabulary is back on rika-chan's live surface "
                           f"after Phase 2 cleaned it: {line.strip()[:120]}")
    for a in allow:
        if a not in seen:
            out.append(f"allow-listed line no longer present: {a[0]} :: {a[1][:60]}")
    return out

@label("GLOBAL-SHAPE-FINAL")
def _():
    # Phase 3 の `GLOBAL-SHAPE-OK` と同じ組み立て直し。基線は Phase 0 が書いた file。
    import difflib
    G = pathlib.Path("harness/global/CLAUDE.md")
    TRIGGER = ("- When a decision has been reached, read the doc-ops skill and record it there. "
               "It holds the roles, the ledger forms, and the state layer.")
    base = {}
    for line in pathlib.Path(BASE).read_text().splitlines():
        q = line.split()
        if len(q) == 3 and q[0] == "bytes": base["bytes"] = q[2]
        if len(q) == 2: base[q[0]] = q[1]
    out = [f"baseline has no {k} row" for k in ("langpolicy", "globalhead", "bytes")
           if k not in base]
    if out: return out
    if not G.is_file(): return ["harness/global/CLAUDE.md is gone"]
    lines = G.read_text(encoding="utf-8").splitlines(keepends=True)
    s = next((i for i, l in enumerate(lines) if l.startswith("## Language policy")), None)
    if s is None: return ["harness/global/CLAUDE.md has no '## Language policy' heading"]
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    head, lp = "".join(lines[:s]), "".join(lines[s:e])
    if hashlib.sha256(head.encode()).hexdigest() != base["globalhead"]:
        out.append("what stands above '## Language policy' changed after Phase 3")
    if hashlib.sha256(lp.encode()).hexdigest() != base["langpolicy"]:
        out.append("the Language policy section changed after Phase 3")
    want = head + lp + "## Documentation governance\n\n" + TRIGGER + "\n"
    if "".join(lines) != want:
        d = "".join(difflib.unified_diff(want.splitlines(keepends=True),
                                         lines, "want", "got"))
        out.append("harness/global/CLAUDE.md is no longer exactly head + Language policy + "
                   "'## Documentation governance' + blank + the trigger line:\n" + d[:2000])
    return out

@label("SYMLINK-OK")
def _():
    out = []
    # doc-ops だけでなく rika-chan も見る。Phase 4 が gate を足すのは repo の中の正本で、
    # `~/.claude/skills/rika-chan` がその symlink でない(実体の複製、または欠落)なら、
    # 観測2が読む「doc-ops 無しで拒まれる状態」はそもそも配られていない ── 観測が
    # 成り立つ前提そのものなので、ここで名指す。
    # `registry.toml` の `[skills.*]` はどちらも `targets = ["claude", "codex"]` で、
    # `[targets]` はその2つを `~/.claude/skills` と `~/.agents/skills` に写す。`install` は
    # **宣言された target 全部**に張るので、片面だけ見る検査では codex 面の取りこぼしが見えない。
    for name in ("doc-ops", "rika-chan"):
        want = pathlib.Path(f"skills/{name}").resolve()
        for root in (".claude/skills", ".agents/skills"):
            link = pathlib.Path.home() / root / name
            if not link.is_symlink():
                out.append(f"{link} is not a symlink, so what is installed is not this repo's {want}")
            elif link.resolve() != want:
                out.append(f"{link} -> {link.resolve()}, expected {want}")
    return out

def base_rows():
    b = {}
    for line in pathlib.Path(BASE).read_text().splitlines():
        q = line.split()
        if len(q) == 2: b[q[0]] = q[1]
    return b

# `- name: value` の行を拾い、次の桁0の `- name:` 行までを1つの値として束ねる。
def fields(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^- ([a-z-]+): ?(.*)$", line)
        if m: cur = m.group(1); out[cur] = m.group(2)
        elif cur is not None: out[cur] += "\n" + line
    return out

@label("LEDGER-GREW")
def _():
    base = base_rows()
    out = []
    for k in ("units", "relations", "grokops", "herdrops", "todoline"):
        if k not in base: out.append(f"baseline has no {k} row")
    if out: return out
    # 増えた record は mtime ではなく基線との**差集合**で特定する
    # (checkout は mtime を保存するので、古い file が最新に見えることがある)。
    was = set(pathlib.Path(RECS).read_text().splitlines())
    units = sorted(pathlib.Path("docs/decisions/units").glob("*.md"))
    rels = sorted(pathlib.Path("docs/decisions/relations").glob("r-*.md"))
    gone = sorted(n for n in was if n.startswith(("units/", "relations/"))
                  and not pathlib.Path("docs/decisions").joinpath(n).exists())
    if gone:
        out.append(f"records disappeared since the baseline (the ledger is append-only): {gone}")
    new_u = [q for q in units if f"units/{q.name}" not in was]
    new_r = [q for q in rels if f"relations/{q.name}" not in was]
    # この作業の record は、件数ではなく**中身**で名指す。別 session が同時に1件足しても、
    # その1件は question が違うので mine には入らず、ここは緑のまま別件として報告される。
    # 名指しに使うのは **question の逐語一致だけ**。choice の中身で絞り込んではいけない
    # ── 絞り込みに使うと、同じ問いを逐語で持つ2件目が「条件に合わない」として note へ
    # 落ち、`len(mine_u) == 1` が成り立ったまま緑になる。この問いは計画が逐語で固定した
    # 1本で、それを引用した新 record が2件在れば、どちらがこの走行のものか決まらない
    # ── それは別 session の無関係な record ではなく、**この決定の重複**。だから
    # choice は絞り込みではなく、1件に絞れたあとの**判定**として当てる。
    def is_mine(q):
        return fields(q.read_text(encoding="utf-8")).get("question", "").strip() == QUESTION
    mine_u = [q for q in new_u if is_mine(q)]
    if len(mine_u) == 1:
        # ここから下は「どちらに決めたか」の判定。`doc-ops` を含むだけでは、同じ問いに
        # **逆の**答えを書いた unit も通るので、done_criteria が挙げる3つの面を名指して
        # いること、さらに計画が逐語で固定した3句を持つことまで見る。
        c = fields(mine_u[0].read_text(encoding="utf-8")).get("choice", "")
        missing_names = [w for w in ("doc-ops", "harness/global/CLAUDE.md", "rika-chan")
                         if w not in c]
        if missing_names:
            out.append(f"the new unit's choice does not name {missing_names}; this plan's "
                       "decision is about all three surfaces, so a choice that leaves one out "
                       "is not this decision")
        # Phase 2 が owner 裁定を残した走行では、その事実をこの unit が surface する
        # ことになっている(Phase 2 の「When it does not work」)。observed.md に
        # その行が在るときだけ要求する ── 通らなかった道について書かせない。
        obsp5 = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
        obst5 = obsp5.read_text(encoding="utf-8") if obsp5.is_file() else ""
        body5 = mine_u[0].read_text(encoding="utf-8")
        for pth in re.findall(r"(?m)^phase 2: owner ruling kept at (.+?) ::", obst5):
            if pth not in body5:
                out.append(f"_dev/plan/doc-ops-skill.observed.md records an owner ruling kept at "
                           f"{pth}, but the new decisions unit never names that path -- Phase 2 "
                           "surfaces it here and nowhere else")
        for phrase in CHOICE_MUST:
            if phrase not in c:
                out.append(f"the new unit's choice does not contain {phrase!r}, so it names the "
                           "three places without saying which way the decision went; this plan "
                           "fixes all three clauses verbatim")
    # relation は object ではなく **subject が新 unit であること**で名指す。同じ object を
    # 継ぐ relation を別 session が足しても、subject が違うので混ざらない。
    stems = {q.stem for q in mine_u}
    # 数えるのは subject だけ ── object でも絞ると、同じ新 unit を subject に持つ
    # 余分な relation が「別 session のもの」として note に流れ、「ちょうど1件」が
    # 成り立たないまま緑になる。object と type は、1件に絞れたあとで見る。
    mine_r = [q for q in new_r
              if fields(q.read_text(encoding="utf-8")).get("subject", "").strip() in stems]
    other = [q.as_posix() for q in new_u if q not in mine_u] + [q.as_posix() for q in new_r if q not in mine_r]
    if other:
        print("note: records added since the baseline that are not this work's: " + ", ".join(other), file=sys.stderr)
    if len(mine_u) != 1:
        out.append(f"{len(mine_u)} new units carry this plan's question verbatim, expected 1: "
                   f"{[q.as_posix() for q in mine_u]}. 0 means this run's unit was never written; "
                   "2 or more means the same fixed question was written twice, and which one is "
                   "this run's cannot be decided -- fold them into one unit rather than narrowing "
                   "this check by the choice text")
    if len(mine_r) != 1:
        out.append(f"{len(mine_r)} new relations have this work's unit as subject, expected 1: {[q.as_posix() for q in mine_r]}")
    if len(mine_u) == 1 and len(mine_r) == 1:
        state["unit"], state["relation"] = mine_u[0], mine_r[0]
        uf = fields(mine_u[0].read_text(encoding="utf-8"))
        if "model=" not in uf.get("provenance", ""):
            out.append(f"{mine_u[0]}: the provenance field has no model=")
        conf = uf.get("confirmation", "")
        # confirmation は「非空」でも「一部を名指す」でも足りない。Phase 0〜4 の label を
        # 全部(重複を畳んで36個)名指していること。部分文字列ではなく token で照合する
        # ── `CHECK-OK` は `FINAL-CHECK-OK` の部分文字列なので、`in` では区別できない。
        names = set(re.findall(r"[A-Z][A-Z0-9-]+", conf))
        want_labels = ["PRECONDITION-CLEAN", "CLEAN", "SELFTEST-1-OK",
                       "SELFTEST-2-OK", "CHECK-OK", "BASELINE-OK",
                       "RECORDS-OK", "TODO-PLANTED", "BYTE-IDENTICAL-4",
                       "EXTRACTS-VERBATIM", "SKILLMD-OK", "REGISTRY-OK",
                       "VALIDATE-OK", "HOOKS-TEST-HOOKS", "HOOKS-TEST-UNEXPECTED",
                       "HOOKS-TEST-OTHER", "SKILLCTL-TESTS-OK", "RIKA-CLEAN",
                       "REPOSHAPE-EXACT", "STEPS-RENUMBERED", "CODE-UNCHANGED",
                       "NO-COLLATERAL", "TESTS-OK",
                       "TRIGGER-EXACT", "NO-ROLE-NAMES", "NO-RIKA-MENTION",
                       "GLOBAL-SHAPE-OK", "RENDER-OK", "BUDGET-OK",
                       "RENDER-TESTS-OK", "MECHANISM-OBSERVED", "HOOKS-DECLARED",
                       "HOTPATH-MARK", "RIKA-VOCAB-OK", "SKILLS-DELTA-DOC-OPS",
                       "VALIDATE-ALL-OK"]
        # 部分集合では足りない。足りない label も、在りもしない label(`FAKE-PROOF`)も、
        # この Phase 自身の label(自分で自分を確認する循環)も、同じ一致判定で落とす。
        # だから `confirmation` には label 以外の全大文字語を書かない。
        want_set = set(want_labels)
        if names != want_set:
            out.append(f"{mine_u[0]}: the capitalised tokens in confirmation are not exactly the "
                       f"Phase 0-4 labels. missing {sorted(want_set - names)}, "
                       f"unexpected {sorted(names - want_set)} (a Phase 5 label here would make "
                       "this validation confirm its own output)")
        # Language policy は governance ledger を英語と定めている。question を逐語照合
        # しても、それ以外の field が日本語のまま通る。record 全体を見る。
        for q in (mine_u[0], mine_r[0]):
            foreign = [(l.strip()[:80], nonenglish(l))
                       for l in q.read_text(encoding="utf-8").splitlines() if nonenglish(l)]
            if foreign:
                out.append(f"{q}: the record carries non-English lines, which the Language policy "
                           f"forbids in a governance ledger (line, the non-English letters in "
                           f"it): {foreign[:3]}")
        rf = fields(mine_r[0].read_text(encoding="utf-8"))
        if rf.get("type", "").strip() != "supersedes":
            out.append(f"{mine_r[0]}: type is {rf.get('type')!r}, expected 'supersedes'")
        if rf.get("subject", "").strip() != mine_u[0].stem:
            out.append(f"{mine_r[0]}: subject is {rf.get('subject')!r}, expected the new unit {mine_u[0].stem}")
        if rf.get("object", "").strip() != "d-ah-20260918-004":
            out.append(f"{mine_r[0]}: object is {rf.get('object')!r}, expected d-ah-20260918-004")
    # TODO の完了行が片づいたこと
    line = "- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill."
    if hashlib.sha256(line.encode()).hexdigest() != base["todoline"]:
        out.append("todoline baseline does not match the line this plan names")
    if line in pathlib.Path("docs/TODO.md").read_text(encoding="utf-8"):
        out.append("the completed TODO line is still in docs/TODO.md")
    # out_of_scope の機械検査。関数は Phase 0 と1字違わぬこと。
    def tree(d):
        acc = hashlib.sha256()
        for n in listing(d):
            acc.update(n.encode()); acc.update(b"\0")
            acc.update(pathlib.Path(n).read_bytes()); acc.update(b"\0")
        return acc.hexdigest()
    for key, d in (("grokops", "skills/grok-ops"), ("herdrops", "skills/herdr-ops")):
        if tree(d) != base[key]:
            out.append(f"{d} changed since the baseline (out_of_scope)")
    return out

@label("OBSERVED")
def _():
    if not OBS.exists(): return ["observed file missing"]
    text = OBS.read_text(encoding="utf-8")
    H = ("## observation 1: a decision routed by doc-ops",
         "## observation 2: rika-chan refused without doc-ops",
         "## observation 3: rika-chan ran clean after doc-ops")
    out = []
    # 見出し h の**行そのもの**を探し、file 全体でちょうど1本であることを要求する。
    # 部分文字列で探すと、同じ語句を含む散文が節の代わりに通り、しかも最初の1つしか
    # 見ないので本物の節が下にあっても届かない。本文はその行の次から次の `## ` の手前まで。
    hlines = text.splitlines()
    def body(h):
        # `strip()` だと、4 空白以上 字下げした行 ── markdown では code block で、
        # 見出しではない ── も見出しとして数える。行頭から逐語で当てる。
        at = [i for i, l in enumerate(hlines) if l.rstrip() == h]
        if len(at) != 1:
            out.append(f"the observed file has {len(at)} heading lines reading {h!r}, expected exactly 1")
            return None
        rest = hlines[at[0] + 1:]
        end = next((i for i, l in enumerate(rest) if l.startswith("## ")), len(rest))
        return "\n".join(rest[:end]).strip()
    b1, b2, b3 = (body(h) for h in H)
    PHASE4 = pathlib.Path("skills/rika-chan/SKILL.md")

    def phase4_at():
        """Phase 4 の成果物が commit された時刻(UTC)。file の mtime は使わない ──
        checkout も rebase も作業 tree の mtime をその時刻に書き換えるので、古い marker が
        新しく見えたり、正しい marker が古く見えたりする。commit の時刻ならどちらも
        起きない。掴むのは **subject が `(phase 4)` の commit** で、この path に触れた
        **最後**の commit ではない ── 同じ file に触れた別 session の commit(COMMITS-OK は
        それを observed.md の1行で免除する道を現に持っている)が在ると、床が後ろへ動いて
        正しい marker が「Phase 4 より古い」と判定される。"""
        r = subprocess.run(["git", "log", "--format=%ct\x1f%s", "--", PHASE4.as_posix()],
                           capture_output=True, text=True)
        for l in r.stdout.splitlines():
            ct, _, s = l.partition("\x1f")
            if ct.isdigit() and re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase 4\)$", s):
                return datetime.datetime.fromtimestamp(int(ct), datetime.timezone.utc)
        return None

    def transcript(sid):
        """session id `sid` の transcript file。無ければ None。marker の名前も観測2の
        session も hook payload の `session_id` から来る ── Claude Code は同じ id で
        `~/.claude/projects/<slug>/<id>.jsonl` を書く(実測: この計画を書いた session の
        id でこの path がちょうど1本引ける)。名乗った session が実在しなければ None。"""
        if not re.fullmatch(r"[A-Za-z0-9._-]+", sid or ""):
            return None
        hits = sorted(pathlib.Path.home().glob(f".claude/projects/*/{sid}.jsonl"))
        # 2本以上は「どの走行か決まらない」で、0本と同じく裏が取れていない ── 先頭を
        # 返すと、別 project の同名 session を掴んだまま緑になる。
        return hits[0] if len(hits) == 1 else None

    def invoked(path, name):
        """transcript の中で skill `name` が起動された時刻(ISO8601 文字列)を現れた順に返す。
        起動の経路は2つ在り、どちらも実測した ──
        (a) model が呼ぶと `type` が `assistant` の行の `message.content[]` に
            `{"type": "tool_use", "name": "Skill", "input": {"skill": "<name>"}}` が載る
            (grill を回した session で `grill` / `exsource` / `grill` の3件を数えた)、
        (b) owner が `/name` と打つと `type` が `user` の行の `message.content` が**文字列**で、
            その中に `<command-name>/<name></command-name>` が在る(この機械の transcript 全体で
            369件、うち `/rika-chan` が13件)。
        (a) だけを見ると、owner が打った普通の起動が「起動していない」と読まれて
        正しい走行が赤になる ── この計画を書いた session 自身が (b) の形だった。
        読めない行は飛ばす ── format が変われば0件になり、それを読む側が赤にする。"""
        tag = f"<command-name>/{name}</command-name>"
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if tag not in ln and '"Skill"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            c = (d.get("message") or {}).get("content")
            if d.get("type") == "user":
                s = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
                if tag in s:
                    out.append(d.get("timestamp"))
            elif d.get("type") == "assistant" and isinstance(c, list):
                for b in c:
                    if (isinstance(b, dict) and b.get("type") == "tool_use"
                            and b.get("name") == "Skill"
                            and (b.get("input") or {}).get("skill") == name):
                        out.append(d.get("timestamp"))
        return out

    def as_dt(s):
        """transcript の ISO8601(末尾 `Z`)を aware な datetime に。読めなければ None。"""
        try:
            return datetime.datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        except ValueError:
            return None

    def toolcalls(path):
        """transcript の tool 呼び出しを `(datetime, tool 名)` の列で、現れた順に返す。
        拒否が「最初の一手」だったかを、起動と拒否の**間に何手あったか**で見るために使う。"""
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"tool_use"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    out.append((as_dt(d.get("timestamp")), b.get("name")))
        return out

    def spoken(path):
        """transcript の assistant 発話を `(timestamp, 本文)` の列で、現れた順に返す。
        発話の境目を潰さないのは、貼り付けが**1つの発話の中で連続している**ことを
        見るため ── 全部を1本に連ねると、前の発話の末尾と後の発話の頭を継いだ
        貼り付けが「在る」ことになり、継ぎ接ぎ不可という約束が空文になる。
        本文は畳まずに返す ── 語彙の走査には空白が要る(`six roles` は畳むと消える)。"""
        said = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            txt = "".join(b.get("text") or "" for b in (d.get("message") or {}).get("content") or []
                          if isinstance(b, dict) and b.get("type") == "text")
            if txt:
                said.append((d.get("timestamp"), txt))
        return said

    def typed(path, needle):
        """その session が shell で `needle` を打った跡が transcript に在るか。
        見るのは `Bash` の `command` field だけ ── tool の引数すべてを見ると、
        その名前を**書いた**だけの走行(この計画を書いた session がそうだった)まで
        当たってしまう。誤検知は「rika-chan しか使っていない session で観測し直す」で
        直るが、見落としは直らないので、狭めるのはここまでにする。"""
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if needle not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if (isinstance(b, dict) and b.get("type") == "tool_use"
                        and b.get("name") == "Bash"
                        and needle in ((b.get("input") or {}).get("command") or "")):
                    return True
        return False

    CUT = phase4_at()
    # `%ct` は**秒**。Phase 4 の commit が 10.4 秒に打たれても `CUT` は 10.0 秒になるので、
    # `>= CUT` では commit より**前**(10.2 秒)に生まれた marker や entry も通る。
    # 曖昧なその1秒をまるごと外し、床を「その秒の次」に置く ── 観測は commit のあとに
    # owner が別 session で回すものなので、1秒分厳しくして落ちる正しい走行は無い。
    CUT_AFTER = None if CUT is None else CUT + datetime.timedelta(seconds=1)
    if CUT is None:
        out.append(f"the commit that last touched {PHASE4} cannot be read, so the window all three "
                   "observations are judged against has no floor (is Phase 4 committed?)")

    # refusals.log の1行(Phase 4 が定めた形)。時刻は UTC・末尾 `Z` 固定 ──
    # offset 形式や tz 無しを通すと、下の aware な cutoff と比べて TypeError になる。
    ROW = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)"
                     r" session=(\S+) tool=(\S+) seq=(\d+)$")

    # 形の合わない行は捨てない。捨てると、観測3の「この session に拒否 entry が無い」が
    # 「壊れた行しか無い」と区別できなくなり、観測2の session を名指す壊れた行が居ても
    # 観測3が緑で通る。log 全体を先に検める。
    if RLOG.is_file():
        # 空行も `strip()` も許さない ── Phase 4 の probe と同じ形で検める。空行を
        # 飛ばすと「拒否1回につき1行」が守られているとは言えず、前後に空白を足した行を
        # 通すと、この形以外の行が log に居ることになる。
        junk = [l for l in RLOG.read_text(encoding="utf-8").splitlines()
                if not ROW.match(l)]
        if junk:
            out.append(f"{RLOG} has {len(junk)} line(s) that are not "
                       "'<YYYY-MM-DDThh:mm:ssZ> session=<id> tool=<name|-> seq=<n>', so nothing "
                       f"can be read off it about which sessions it names: {[repr(l)[:90] for l in junk[:3]]}")

    def refusals(sid):
        """log の中の、その session の行を (datetime|None, seq) で返す。log が無ければ空。"""
        if not RLOG.is_file():
            return None
        rows = []
        for l in RLOG.read_text(encoding="utf-8").splitlines():
            mm = ROW.match(l.strip())
            if not mm or mm.group(2) != sid:
                continue
            try:
                ts = datetime.datetime.fromisoformat(mm.group(1).replace("Z", "+00:00"))
            except ValueError:
                ts = None
            rows.append((ts, int(mm.group(4)), mm.group(3)))
        return rows

    if b1 is not None:
        m = re.search(r"(?m)^- marker:[ \t]*(.+?)[ \t]*$", b1)
        if not m:
            out.append("observation 1 has no '- marker: <path>' line, so nothing shows the skill itself ran")
        else:
            mk = pathlib.Path(os.path.expanduser(m.group(1)))
            # marker は mark_ran.py が作るものに限る。任意の file を貼れば通る検査では、
            # 「doc-ops が走った」ことの証拠にならない。
            if mk.parent != STATE or mk.suffix != ".ran":
                out.append(f"observation 1's marker {mk} is not a {STATE}/<session>.ran file, "
                           "so it is not something mark_ran.py produced")
            elif not mk.is_file():
                out.append(f"observation 1 names a marker that does not exist: {mk}")
            else:
                state["session"] = mk.stem
                # 窓: Phase 4 の commit より新しく、この作業の unit と同じか古い。
                if CUT_AFTER is not None and datetime.datetime.fromtimestamp(
                        mk.stat().st_mtime, datetime.timezone.utc) < CUT_AFTER:
                    out.append(f"the marker {mk} is not newer than the commit that finished "
                               f"Phase 4 ({CUT}), so it is left over from an earlier run. The "
                               "floor is the second after that commit because git records "
                               "commit time to the second")
                # 名前(= session id)の裏。path の形と mtime だけでは、手で置いた file と
                # mark_ran.py が落とした file が区別できない ── せめて、名乗った session が
                # この機械で実際に走ったことは transcript で見える。
                tp1 = transcript(mk.stem)
                if tp1 is None:
                    out.append(f"no transcript ~/.claude/projects/*/{mk.stem}.jsonl exists, so the "
                               "marker is named after a session this machine never ran")
                # transcript が在るだけでは足りない ── 実在する session の名前で file を
                # 手で置けば、path の形も mtime も窓もすべて満たせる。その session が
                # doc-ops を**呼んだ**ことまで見る。
                elif not invoked(tp1, "doc-ops"):
                    out.append(f"the transcript for session {mk.stem} never invokes doc-ops "
                               "(neither /doc-ops nor a Skill call names it), so this marker is "
                               "not evidence that the skill ran. Invoke it and observe that run")
                else:
                    # 「doc-ops を通した」と「その記録を doc-ops で書いた」は別の主張。
                    # marker の時刻だけを見ると、unit を手で書いてから60秒以内に
                    # doc-ops を通す順序が通ってしまう。起動の時刻は transcript に
                    # 在るので、記録より**前**であることを見る。
                    ts1 = [datetime.datetime.fromisoformat(x.replace("Z", "+00:00"))
                           for x in invoked(tp1, "doc-ops") if x]
                    if not ts1:
                        out.append(f"the transcript for session {mk.stem} invokes doc-ops but "
                                   "records no timestamp for it, so the invocation cannot be "
                                   "placed before the record it is said to have produced")
                    elif "unit" in state and unit_written(state["unit"]) is None:
                        out.append(f"the new unit {state['unit'].name} has no YYYYMMDD-HHMMSS "
                                   "stamp in its id, so the time it was written cannot be read "
                                   "off its name and this ordering cannot be decided")
                    elif "unit" in state:
                        # 比べる相手は「この marker を落とした起動」── session の中で
                        # **最古**の起動と比べると、古い起動が1本在るだけで、unit を手で
                        # 書いたあとの新しい起動(marker はそちらで更新される)が素通りする。
                        # marker の時刻以前の起動のうち**最新**の1本がそれ。
                        mt = datetime.datetime.fromtimestamp(
                            mk.stat().st_mtime, datetime.timezone.utc)
                        cand = [x for x in ts1 if x <= mt]
                        ut = unit_written(state["unit"])
                        if not cand:
                            out.append(f"every doc-ops invocation in session {mk.stem} is newer "
                                       f"than the marker {mk.name}, so no run of the skill can "
                                       "have dropped it")
                        elif max(cand) > ut:
                            out.append(f"the doc-ops run that dropped {mk.name} started at "
                                       f"{max(cand).isoformat()}, after the unit it is said to "
                                       "have produced was written: the record was not routed "
                                       "by the skill")
                # 上限は60秒。0 にはしない ── marker を落とすのは PostToolUse hook で、
                # unit を書いたその tool 呼び出しの**あと**に発火しうるので、marker が
                # unit よりわずかに新しくなる経路が実在する。分単位で新しければ、
                # 記録を手で書いたあとに doc-ops を通した順序なので赤にする。
                uw = unit_written(state["unit"]) if "unit" in state else None
                if uw is not None and datetime.datetime.fromtimestamp(
                        mk.stat().st_mtime, datetime.timezone.utc) > uw + datetime.timedelta(seconds=60):
                    out.append(f"the marker {mk} is more than 60 seconds newer than the unit "
                               "it is supposed to accompany, so doc-ops ran after the record was written")
                # 下限も要る。Phase 4 より新しいだけでは、Phase 4 の直後に doc-ops を1度通し、
                # そのあと好きなだけ経ってから記録を手で書いても通ってしまう ── 観測1の主張は
                # 「この記録を doc-ops を**通して**書いた」で、両者は1回の作業のはず。
                # 30分は寛大に取った許容で、+60 秒(hook の発火順)と非対称なのはそのため。
                if uw is not None and datetime.datetime.fromtimestamp(
                        mk.stat().st_mtime, datetime.timezone.utc) < uw - datetime.timedelta(seconds=1800):
                    out.append(f"the marker {mk} is more than 30 minutes older than the unit it is "
                               "supposed to accompany, so it is an earlier doc-ops run being reused")
        for key, want in (("unit", "unit"), ("relation", "relation")):
            m = re.search(rf"(?m)^- {key}:[ \t]*(.+?)[ \t]*$", b1)
            if not m:
                out.append(f"observation 1 has no '- {key}: <path>' line")
            elif want not in state:
                out.append(f"observation 1's {key} cannot be checked because LEDGER-GREW did not identify one")
            elif pathlib.Path(m.group(1)) != state[want]:
                out.append(f"observation 1 names {key} {m.group(1)}, but the record new since the baseline is {state[want]}")
        if not re.search(r"(?m)^-- P1: Move the six governance roles out of rika-chan and global CLAUDE\.md into a doc-ops skill\.$", b1):
            out.append("observation 1 does not carry the git-diff deletion line for the completed TODO item "
                       "(a line starting with '-- P1: Move the six governance roles')")
        # その1行だけを書いても上は通る。手順が求めているのは `git diff -- docs/TODO.md` の
        # **出力そのまま**なので、diff の骨(file を名指す header と hunk header)まで要る。
        # 骨は人が思い出して書ける形ではなく、貼り付けの出所を示す。
        head_ok = (re.search(r"(?m)^diff --git a/docs/TODO\.md b/docs/TODO\.md$", b1)
                   or (re.search(r"(?m)^--- a/docs/TODO\.md$", b1)
                       and re.search(r"(?m)^\+\+\+ b/docs/TODO\.md$", b1)))
        if not head_ok:
            out.append("observation 1 carries the deletion line but not the diff it came from: paste "
                       "`git diff -- docs/TODO.md` as it printed, including the "
                       "'diff --git a/docs/TODO.md b/docs/TODO.md' (or '--- a/' and '+++ b/') header")
        if not re.search(r"(?m)^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@", b1):
            out.append("observation 1's diff has no hunk header ('@@ -n,m +n,m @@'), so it is not "
                       "the output of `git diff -- docs/TODO.md`")

    if b2 is not None:
        if "run the doc-ops skill first" not in b2:
            out.append("observation 2's own body does not carry the refusal string 'run the doc-ops skill first' "
                       "(a match elsewhere in the file does not count)")
        m = re.search(r"(?m)^- session:\s*(\S+)\s*$", b2)
        if not m:
            out.append("observation 2 has no '- session: <id>' line, so its paste cannot be tied "
                       "to a refusal the gate itself recorded")
        else:
            sid = m.group(1)
            if transcript(sid) is None:
                out.append(f"no transcript ~/.claude/projects/*/{sid}.jsonl exists, so observation 2 "
                           "names a session this machine never ran")
            rows = refusals(sid)
            # 貼り付け text だけでは「本当に拒まれた」ことの証拠にならない。entry を読む
            # ── mtime だけを見ると、空の log も touch しただけの log も通ってしまう。
            if rows is None:
                out.append(f"{RLOG} does not exist, so no refusal was recorded by the gate itself")
            elif not rows:
                out.append(f"{RLOG} carries no entry for session {sid}: the paste is not backed by "
                           "a refusal the gate wrote")
            else:
                fresh = [r for r in rows
                         if r[0] is not None and CUT_AFTER is not None and r[0] >= CUT_AFTER]
                first = [r for r in fresh if r[1] == 1]
                if not fresh:
                    out.append(f"{RLOG}: every entry for session {sid} predates the commit that "
                               "finished Phase 4 (or carries a timestamp this check cannot read)")
                elif not first:
                    out.append(f"{RLOG}: no seq=1 entry for session {sid}, so the refusal was not "
                               "on that session's first hooked tool call")
                elif all(r[2] == "-" for r in first):
                    # entry を書くのは gate script 自身なので、script に手で JSON を流しても
                    # 同じ行が出る。`tool=-` は payload が tool を名指さなかった証 ── hook
                    # から来た拒否なら、拒まれた呼び出しの tool 名がそこに載っている。
                    out.append(f"{RLOG}: session {sid}'s seq=1 entry carries tool=-, so it was not "
                               "written for a hooked tool call but by running the gate by hand")
                # `seq=1` は **gate が見た**最初の呼び出しで、それだけでは「rika-chan の
                # 最初の一手」にならない ── 呼ぶ前の手は hook を通らないので番号に出ない。
                # その session が rika-chan を呼んでいること、拒否がその呼び出しより
                # あとであることを transcript で見る。拒まれた呼び出し**そのもの**が
                # transcript に残るかは実測していないので、それには寄りかからない。
                tp2 = transcript(sid)
                if tp2 is not None:
                    ck = invoked(tp2, "rika-chan")
                    if not ck:
                        out.append(f"the transcript for session {sid} never invokes rika-chan, "
                                   "so the refusal was not written for a rika-chan run")
                    elif not ck[0]:
                        # 黙って飛ばすと、timestamp の無い行を1本置くだけで順序の検査が
                        # 消える。`first` の行は `fresh` が時刻を持つものだけに絞って
                        # いるので、None になりうるのはこちらだけ。
                        out.append(f"the transcript for session {sid} records the call that "
                                   "invoked rika-chan without a timestamp, so the refusal "
                                   "cannot be placed after it")
                    elif first[0][0] < datetime.datetime\
                            .fromisoformat(ck[0].replace("Z", "+00:00")):
                        out.append(f"{RLOG}: session {sid}'s seq=1 refusal is older than the "
                                   f"call that invoked rika-chan ({ck[0]}), so it was not "
                                   "written for that run's first move")
                    else:
                        # `seq=1` は log の**中で**最初というだけなので、起動と拒否の
                        # **間の手数**を transcript でも数える。拒まれた呼び出しそのものが
                        # transcript に残るかは実測できていない(deny する hook がまだ無い)
                        # ので、0手(残らない)と1手(残る)の両方を許し、2手以上を赤にする。
                        # 「1手を許すと、通った1手目のあとに2手目が拒まれた形も通る」には
                        # ならない ── Phase 4 が置く hook は `matcher: "*"`(全 tool)で
                        # `once: true` と逐語で固定してあり、`HOOKS-DECLARED` がその block を
                        # 逐語で見る。`once` は「**成功した**1回で外れる」であって「1回で
                        # 外れる」ではない(exit 2 で塞いだ走行は残る ── hooks 文書の
                        # Common fields)。だから 1手目を**通した**(exit 0 = 成功)hook は
                        # そこで外れ、2手目にはもう走らないので拒否 entry 自体が生まれない。
                        # 逆に 1手目を拒んだなら hook は残るが、その拒否が `seq=1` として
                        # log に在るので、ここで数える「間の手数」は 0 か 1 のままである。
                        # (`once` の外れ方が文書どおりかは Phase 4 の probe が測る。)
                        t0, t1 = as_dt(ck[0]), first[0][0]
                        between = [c for c in toolcalls(tp2)
                                   if c[0] is not None and t0 < c[0] < t1]
                        if len(between) > 1:
                            out.append(f"session {sid} made {len(between)} tool calls between "
                                       f"invoking rika-chan and the refusal ({[c[1] for c in between][:5]}), "
                                       "so the gate did not refuse the run's first move")
            if (STATE / f"{sid}.ran").exists():
                out.append(f"session {sid} has a doc-ops marker, so it was not a run without doc-ops")
            # marker は消せる。起動そのものは transcript に残るので、そちらも見る。
            if transcript(sid) is not None and invoked(transcript(sid), "doc-ops"):
                out.append(f"session {sid} invokes doc-ops in its transcript, so it was not a "
                           "run without doc-ops even if no marker is there now")
            # log の行を書くのは gate script 自身なので、同じ session で script を手で
            # 叩いていれば、その行は hook 由来と見分けられない。叩いた跡は transcript の
            # 引数に残る。**この検査が決めないこと**: 別の session や別の端末から
            # 叩いた場合までは見えない ── そこは観測を書く側の誠実さに委ねる。
            if transcript(sid) is not None and typed(transcript(sid), GATE_BASENAME):
                out.append(f"session {sid} runs {GATE_BASENAME} as a command in its own "
                           "transcript, so the refusal row it points at cannot be told apart "
                           "from that hand-run: observe a session that only used rika-chan")

    if b3 is not None:
        # ここは file の面ではなく**走行が喋ったこと**を見るので、Phase 2 より広い ──
        # outcome の例は「6役の話が1行も出ない」で、`six governance roles` と言えば
        # それは6役の話。大小と区切りも問わない(`SIX-ROLE`、`Six Role`、`six  role`)。
        pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+(?:governance[-\s]+)?roles?'
                         r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
        hits = [l.strip()[:120] for l in b3.splitlines() if pat.search(l)]
        if hits:
            out.append("observation 3 (the permitted rika-chan run) still emits six-role vocabulary: " + "; ".join(hits[:5]))
        # 上の pattern は「6役」という**呼び名**しか見ない。役の**名前**を並べて論じる返りは
        # 素通りする ── outcome の例は「6役の話が1行も出ない」なので、それでは観測にならない。
        # 1語では落とさない(`archive` も `decisions` も単独なら普通の英語)。同じ行に2つ以上
        # 並んだら、それは役の話をしている。
        ROLES = ("TODO", "STATUS", "decisions", "archive", "knowledge", "rulings")

        def roleclash(txt):
            """6役の**名前**が2つ以上出てくれば、その形を返す。無ければ None。
            大小も行も問わない ── 大文字だけを見る検査は
            `Todo and Status remain governance records.` を、同じ行だけを見る検査は
            `Todo tracks work.` / `Status describes current truth.` の2行を素通りした
            (どちらも実測)。距離や綴りで緩めた案はその都度抜け道を残したので、ここは
            **1語は普通の英語として通し、別々の2語で赤**の1本にする。
            file 名や path の中の語は数えない(`docs/archive/`、`TODO.md`、`docs/STATUS.md`)
            ── 場所を指しているだけで、役を論じてはいない。ただし `/` の両側がどちらも
            役名なら、それは path ではなく役の**並記**として数える ── `/` に触れた語を
            まとめて外す書き方では `TODO/STATUS remain the two governance ledgers.` が
            2役を論じたまま素通りした(実測で `hits` が空になった)。
            これは厳しい側に倒した判定で、普通の英語が2語並べば赤になる
            (`the status of the sweep is clean and the archive is old` がそう)。
            そのときに何をするかは Phase 5 の「When it does not work」に書いてある ──
            緩めて通すのではなく、owner に返す。"""
            lower = {w.lower() for w in ROLES}
            hits = {}
            for w in ROLES:
                for m in re.finditer(rf"(?<![A-Za-z]){w}(?![A-Za-z])", txt, re.I):
                    # 見るのはその語を含む**空白で切った token** 1つ。`/` に隣り合うか
                    # だけを見る書き方では、2役の間に立った `/` が両方を外した(実測)。
                    a = max(txt.rfind(" ", 0, m.start()),
                            txt.rfind("\n", 0, m.start())) + 1
                    ends = [x for x in (txt.find(" ", m.end()), txt.find("\n", m.end()))
                            if x != -1]
                    tok = txt[a:min(ends) if ends else len(txt)].strip(".,;:!?()[]{}<>\"'`")
                    segs = [s for s in tok.split("/") if s]
                    bare = [re.sub(r"\.[A-Za-z0-9]+$", "", s).lower() for s in segs]
                    # 拡張子が付けば file 名(`TODO.md`)。`/` が在っても、`/` で切った
                    # どの片も役名なら path ではなく並記(`TODO/STATUS`)── `docs/` や
                    # `relations/` のような役名でない片が1つでも在れば path。
                    if (re.search(r"\.[A-Za-z0-9]+$", tok)
                            or ("/" in tok and not (bare and all(s in lower for s in bare)))):
                        continue      # path や file 名の中
                    hits.setdefault(w, txt[max(0, m.start() - 30):m.end() + 30].strip())
            if len(hits) >= 2:
                return ("the six roles named in it: "
                        + "; ".join(f"{w} in {q!r}" for w, q in sorted(hits.items())[:3]))
            return None

        clash = roleclash(b3)
        if clash:
            out.append("observation 3 is still discussing the six roles -- " + clash)
        # 空でないだけでは通る ── 座席が `ok` の2字でこの検査を通した。走行の返りと
        # 言えるだけの嵩と、観測1と同じ session を名乗っていることまで求める。
        # 嵩を測るのは `- session:` 行を除いた**貼り付けそのもの**。その行は観測を書く側が
        # 足すもので、走行の返りではない ── 数に入れると 40字ぶん下駄を履く。
        paste = "".join("".join(l.split()) for l in b3.splitlines()
                        if not l.strip().startswith("- session:"))
        if not b3.strip():
            out.append("observation 3's body is empty")
        elif len(paste) < 200:
            out.append(f"observation 3's pasted output is {len(paste)} characters excluding "
                       "whitespace and the '- session:' line, too short to be a rika-chan run's "
                       "output (this plan asks for 200)")
        # 字数も語彙も「貼り付けが**その走行の返りである**」ことは決めない ── 条件を
        # 満たす 200字を書けば通る。名乗った session の transcript と突き合わせる。
        tp3 = transcript(state.get("session", ""))
        rk = [x for x in invoked(tp3, "rika-chan") if x] if tp3 is not None else []
        if tp3 is None:
            out.append("observation 3 cannot be backed: no single transcript resolves for the "
                       "session observation 1 names, so there is nothing to check the paste against")
        elif not rk:
            out.append("the transcript for observation 1's session never invokes rika-chan with "
                       "a timestamp, so there is no run whose output the paste could come from")
        else:
            # 貼り付けだけを見ると、汚い返りのあとに無関係なきれいな発話を貼れば通る。
            # outcome の例は走行の**返り**についての主張なので、rika-chan を起動した
            # あとの発話すべてを6役語彙で走査する。timestamp は同じ file が書いた
            # 同じ形の ISO8601 なので、文字列のまま比べてよい。
            # 走行の範囲は、**貼り付けが在る発話を挟む2つの起動の間**。最古の起動から
            # 末尾までを見ると、同じ session の別の走行(doc-ops を通す前のものなど)の
            # 発話まで数え、きれいな走行が別の走行のせいで赤くなる。最新の起動を起点に
            # すると逆に、汚い走行のあとで起動し直すだけで素通りする。だから貼り付けの
            # 在処で挟む ── 観測しているのは「その貼り付けを出した走行」1本。
            utt = [m for m in spoken(tp3) if m[0]]
            # 同じ text が session の中で二度以上出ることがある ── 起動より**前**に出た
            # 写しもありうる。最初の1つを取ると、その写しを掴んで正しい貼り付けが落ち、
            # 最後の1つを取ると、汚い走行のあとに同じ text を言い直すだけで素通りする。
            # だから候補は**すべて**見る: 起動に挟まれるものだけを走行と認め、その窓を
            # 1つずつ走査して union を見る ── 同じ返りが二度出ているなら、どちらの
            # 走行も6役を喋っていないことが要る。
            hosts = [m[0] for m in utt if paste and paste in "".join(m[1].split())]
            wins = []
            for hst in hosts:
                prev = [x for x in rk if x <= hst]
                if not prev:
                    continue      # rika-chan を起動する前の写し ── 走行の返りではない
                lo = max(prev)
                hi = min([x for x in rk if x > hst], default=None)
                wins.append([m for m in utt if m[0] >= lo and (hi is None or m[0] < hi)])
            after = [m for w in wins for m in w]
            if not hosts:
                out.append("observation 3's pasted text does not occur, contiguous and "
                           "verbatim, inside any single thing the session said: paste one "
                           "stretch of the run's own output, not a summary and not pieces "
                           "joined together")
            elif not wins:
                out.append("observation 3's paste occurs in that session only before rika-chan "
                           "was ever invoked, so it is not the output of a rika-chan run")
            if after:
                dirty = [m[1].strip()[:120] for m in after if pat.search(m[1])]
                if dirty:
                    out.append("what the session said after rika-chan was invoked still carries "
                               f"six-role vocabulary, whatever was pasted: {dirty[:3]}")
                # 語彙だけを当てると、役の**名前**を並べた発話が素通りする ── 貼り付けに
                # は当てている判定を、貼られなかった発話にも当てる。当てるのは発話ごと
                # (走行全体で数えると、長い返りほど偶然で赤くなる)。
                named = [(m[1].strip()[:80], roleclash(m[1])) for m in after]
                named = [x for x in named if x[1]]
                if named:
                    out.append("what the session said after rika-chan was invoked names the six "
                               f"roles, whatever was pasted: {named[:2]}")
        m3 = re.search(r"(?m)^- session:\s*(\S+)\s*$", b3)
        if not m3:
            out.append("observation 3 has no '- session: <id>' line, so nothing ties the pasted "
                       "output to the session whose marker observation 1 names")
        elif "session" in state and m3.group(1) != state["session"]:
            out.append(f"observation 3 names session {m3.group(1)}, but observation 1's marker is "
                       f"for session {state['session']}; they must be the same run")
        # 「走行の返りらしさ」は字数では決まらない。決まるのは、観測1の marker が名指す
        # session が doc-ops を通していて、その session で gate が一度も拒んでいないこと。
        if "session" not in state:
            out.append("observation 3 cannot be tied to a session because observation 1's marker "
                       "did not name one")
        else:
            rows = refusals(state["session"])
            if rows:
                out.append(f"the gate refused {len(rows)} time(s) in session {state['session']}, "
                           "so that session's rika-chan run was not the clean one")
    return out

# この計画が触る path。commit 範囲に居るだけの外来 commit と、この計画の commit を
# 分けるのに使う ── 6 Phase の Targets の和を prefix で畳んだもの。**入れない**のは
# `docs/TODO.md` と `docs/decisions/units|relations/` の2つだけで、どちらも他 session が
# 日常的に追記する面だから(入れると別 session の ledger 追記が赤になる)。落としても
# 取りこぼさないのは、それらを触るこの計画の commit ── Phase 0 と Phase 5 ── が
# 同じ commit で `_dev/plan/doc-ops-skill*` と `docs/STATUS.md` も触るため。
# `docs/decisions/` の2つの README は日次の面ではないので入れる。
# 下の `commit_range` が唯一の利用者。
OURS = ("skills/doc-ops/", "skills/rika-chan/", "harness/global/CLAUDE.md",
        "harness/global/reference/doc-governance-detail.md", "registry.toml",
        "scripts/skillctl.py", "scripts/check_decision_records.py",
        # `tests/` ではなく この1本。Targets が挙げる test file はこれだけなので、
        # dir ごと持ち分にすると、無関係な test を載せた commit が巻き添えの検査を
        # 抜ける(そして別 session の test 変更が この計画のものと判定される)。
        "tests/test_skillctl.py",
        "harness/generated/AGENTS.md", "docs/decisions/README.md",
        "docs/decisions/relations/README.md", "docs/STATUS.md", "_dev/plan/doc-ops-skill")

def ours(q):
    """path `q` がこの計画の持ち分か。`/` で終わる entry だけを prefix として扱う
    ── 全部を prefix にすると `harness/global/CLAUDE.md.bak` を触った別 session の
    commit が この計画のものと判定され、subject の形が違うので赤になる(実測で
    `startswith` が True を返した)。`_dev/plan/doc-ops-skill` だけは、この1本から
    `.md` `.observed.md` `.subs.py` `.baseline.txt` が生えるので prefix のまま。"""
    STEM = "_dev/plan/doc-ops-skill"
    return any(q.startswith(x) if x.endswith("/") else q == x for x in OURS if x != STEM) \
        or q == STEM or q.startswith(STEM + ".")

# Phase ごとの Targets。Global Constraints は「その Phase の Targets に挙げた path だけを
# `git add` する」と言っているので、判定も Phase ごとに持つ ── 全 Phase の和で見ると、
# ある Phase の commit に別の Phase の Target を混ぜても通ってしまう(和の中に在るため)。
# `/` で終わる entry だけが prefix。`git mv` は移動元も移動先も `--name-only` に出るので、
# Phase 1 には移動**元**の4 path も入れる。`_dev/plan/doc-ops-skill.md` は Phase 0 だけ
# ── 走行中に計画を書き換えないという Global Constraint は、ここと、その下の
# 「Phase 0 の commit 以降 計画 file が動いていない」検査の2つで見る。
PHASE_TARGETS = {
    "0": ("_dev/plan/doc-ops-skill.baseline.txt",
          "_dev/plan/doc-ops-skill.baseline.records.txt",
          "docs/TODO.md", "_dev/plan/doc-ops-skill.md"),
    # Phase 1 に `observed.md` は無い ── この Phase の「When it does not work」は label を
    # 1つも名指しておらず、`OBSERVED_LABELS` にも載らないので、書く道が計画に無い。
    # `skills/doc-ops/reference/` を prefix で持つと7 file 目が commit に載っても
    # 素通りするので、6 file を1つずつ書く(`BYTE-IDENTICAL-4` が同じ顔ぶれを当てる)。
    "1": ("skills/doc-ops/SKILL.md",
          "skills/doc-ops/reference/doc-sync.md",
          "skills/doc-ops/reference/check_six_roles.py",
          "skills/doc-ops/reference/list_six_role_targets.py",
          "skills/doc-ops/reference/doc-governance-detail.md",
          "skills/doc-ops/reference/six-role-rules.md",
          "skills/doc-ops/reference/scaffold.md",
          "skills/rika-chan/reference/doc-sync.md",
          "skills/rika-chan/reference/check_six_roles.py",
          "skills/rika-chan/reference/list_six_role_targets.py",
          "harness/global/reference/doc-governance-detail.md",
          "registry.toml", "scripts/skillctl.py", "tests/test_skillctl.py"),
    "2": ("skills/rika-chan/SKILL.md", "skills/rika-chan/reference/repo-shape.md",
          "skills/rika-chan/reference/repo-docs.md",
          "skills/rika-chan/reference/supersession.md",
          "skills/rika-chan/reference/verification.md",
          "skills/rika-chan/reference/detector_rules.py",
          "skills/rika-chan/reference/detectors.md",
          "skills/rika-chan/reference/detect.sh",
          "skills/rika-chan/reference/fleet_survey.py",
          "skills/rika-chan/reference/shape_gate.py",
          "_dev/plan/doc-ops-skill.observed.md"),
    "3": ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md"),
    "4": ("skills/doc-ops/scripts/mark_ran.py",
          "skills/rika-chan/reference/doc_ops_gate.py",
          "skills/doc-ops/SKILL.md", "skills/rika-chan/SKILL.md",
          "_dev/plan/doc-ops-skill.observed.md"),
    "5": ("docs/decisions/README.md", "docs/decisions/relations/README.md",
          "scripts/check_decision_records.py", "skills/rika-chan/reference/runtime.md",
          "docs/STATUS.md", "skills/doc-ops/reference/doc-sync.md",
          "skills/doc-ops/reference/doc-governance-detail.md",
          "skills/doc-ops/reference/six-role-rules.md",
          "skills/doc-ops/reference/scaffold.md",
          "skills/doc-ops/reference/check_six_roles.py",
          "_dev/plan/doc-ops-skill.subs.py", "docs/decisions/units/",
          "docs/decisions/relations/", "_dev/plan/doc-ops-skill.observed.md",
          "docs/TODO.md"),
}

# 記録**そのもの**の綴りで閉じる。directory ごと(`docs/decisions/relations/`)で閉じると、
# その directory に同居する `README.md` まで record 扱いになり、それは Phase 5 が
# 明示の Target として書き換える file なので(`SUBS` の21 entry の1つ)、下の
# `q in records` に当たらず**自分の commit が赤になる**(実測で出た)。record は
# `units/d-*.md` と `relations/r-*.md` で、README はどちらでもない。
RECORD_PREFIX = ("docs/decisions/units/d-", "docs/decisions/relations/r-")

def in_phase(q, n, records=()):
    """path `q` が Phase `n`(文字列)の Targets に在るか。`ours` と同じ prefix 規則。
    ただし decisions の記録 2 綴り(`units/d-`・`relations/r-`)だけは prefix で通さない ── 通すと、この走行の commit に
    別 session の record を何件でも載せられてしまう(`LEDGER-GREW` は自分のもの以外を
    stderr の note に流すだけで赤にしない。それは「他 session を邪魔しない」ための扱いで、
    「他 session の record をこちらの commit に載せてよい」という意味ではない)。ここを
    通れるのは `records` が名指した**この走行の unit と relation** だけ。"""
    if q.startswith(RECORD_PREFIX):
        # Phase 5 以外はそもそも decisions を触らない ── `records` を全 Phase に効かせると、
        # 例えば Phase 1 の commit にこの走行の unit を混ぜても通ってしまう(実測で出た)。
        return n == "5" and q in records
    return any(q.startswith(x) if x.endswith("/") else q == x
               for x in PHASE_TARGETS.get(n, ()))

# `(found by <LABEL>)` の `<LABEL>` は任意の全大文字語ではない。Global Constraints の1番は
# 「その Phase の『When it does not work』がその path の**見つけ方**を名指しているときに限り
# 許す」と書いている ── 名指しているのは Phase 2 の `RIKA-CLEAN` と Phase 5 の
# `NO-LIVE-OLD-PATH` の2つだけで、他の Phase にこの道は無い。label の綴りを機械が決めないと、
# `(found by ANYTHING)` と1行書くだけで任意の path が Targets の外から commit に載る。
OBSERVED_LABELS = {"2": ("RIKA-CLEAN",), "5": ("NO-LIVE-OLD-PATH",)}
# 免除は label だけでなく **path の範囲**でも閉じる。path 側の pattern は空白を含む path も
# 通すので(この repo に空白入りの tracked path が実在する)、label を正しく書いた行でも、
# その label が走査しない面の path を名指せば免除が効いてしまう。
# `RIKA-CLEAN` が見るのは `skills/rika-chan/` だけ、`NO-LIVE-OLD-PATH` は凍結記録を見ない ──
# その外の path を「その label が見つけた」と書いた行は、書いてある内容が偽。out_of_scope の
# lane は Phase 5 の「When it does not work」が**止めて owner に返す**と決めた先なので、
# どの label でも免除にならない。
OBSERVED_SCOPE = {"2": ("skills/rika-chan/",), "5": None}   # None = 下の2つを除く全面
OUT_OF_SCOPE = ("skills/grok-ops/", "skills/herdr-ops/",
                "contracts/grok-ops", "contracts/herdr-ops")
FROZEN_PREFIX = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
                 "docs/archive/", "_dev/plan/", ".worktrees/")
# Phase 3 が byte 単位で形を決めた2 file。`TRIGGER-EXACT` と `GLOBAL-SHAPE-OK` が
# `harness/global/CLAUDE.md` を、`RENDER-OK` が `harness/generated/AGENTS.md` を
# 「Phase 3 の出力そのもの」として固定しているので、あとの Phase が免除で触ると、
# 固定を確かめた検査はもう走らない(`AGENTS.md` は `render_harness.py` の生成物でも
# あり、直し方は手で書き換えることではなく render をやり直すこと)。この2つに
# `NO-LIVE-OLD-PATH` が当たったら、それは Phase 3 の出力が間違っているということ
# ── 計画の穴として owner に返す先で、1行書いて通す先ではない。
PHASE3_FIXED = ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md")

def observed_scope_ok(n, q):
    if q.startswith(OUT_OF_SCOPE) or q.startswith(FROZEN_PREFIX) or q in PHASE3_FIXED:
        return False
    allow = OBSERVED_SCOPE.get(n)
    return allow is None or q.startswith(allow)

def observed_adds(n):
    """その Phase について `observed.md` が「Targets の外に足した」と記録した path の集合。
    Global Constraints の1番は、計画を書き換える代わりにこの1行を書いて進む道を定めて
    いる(行の形は各 Phase の「When it does not work」が逐語で決めている)。静的な
    `PHASE_TARGETS` だけで見ると、その道を通った正しい走行の commit が必ず赤になる ──
    だから同じ1行を、commit の側でも免除として読む。任意の path を許す抜け道にはならない:
    行は `(found by <LABEL>)` まで含む形でしか読まれず、`<LABEL>` はその Phase について
    計画が名指した label(`OBSERVED_LABELS`)だけで、書いた事実が file に残る。"""
    labels = OBSERVED_LABELS.get(n, ())
    if not labels:
        return set()      # この Phase には「Targets の外に足す」道が計画に無い
    q = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    txt = q.read_text(encoding="utf-8") if q.is_file() else ""
    pat = re.compile(r"(?m)^phase %s: added (.+) \(found by (?:%s)\)$"
                     % (re.escape(n), "|".join(re.escape(x) for x in labels)))
    return {m.group(1) for m in pat.finditer(txt) if observed_scope_ok(n, m.group(1))}

def commit_range():
    """(この計画の commit の [(sha, subject, 持ち分でない path)], 範囲が決まらなければ理由)。"""
    # 範囲の左端は、Phase 0 が基線 file を足した commit ── 基線に sha を足さなくても
    # 決まるので、Phase 0 の13行はそのまま。`^` は root commit で落ちるので使わず、
    # HEAD からの一覧を切る。
    r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                       capture_output=True, text=True)
    adds = r.stdout.split()
    if len(adds) != 1:
        return None, (f"{len(adds)} commits add {BASE}, expected 1, so the plan's commit range "
                      "cannot be bounded")
    r = subprocess.run(["git", "log", "--format=%H\x1f%s"], capture_output=True, text=True)
    rows = [l.split("\x1f", 1) for l in r.stdout.splitlines() if "\x1f" in l]
    ids = [a for a, _ in rows]
    if adds[0] not in ids:
        return None, f"the commit that added {BASE} is not an ancestor of HEAD"
    # 範囲に居る commit が全部この計画のものとは限らない ── 別 session の commit も、
    # 時刻で挟まれば入る。この計画の Targets を1つも触らない commit は素通しする。
    # 触っている外来 commit は衝突なので赤にし、observed.md の1行 ── `phase 5: commit <sha> is another session's :: <その subject 逐語>` ── でだけ免除する
    # (Global Constraints 1番の道 ── 走行中に判定を読み替えるのではなく、免除の条件を
    # ここに書いておき、免除した事実を file に残させる)。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
    # 免除は subject を**逐語で引用**させる。sha だけの行だと、自分の不出来な commit の
    # sha を写すだけで判定を黙らせられる ── 引用が要れば、何を免除したのかが file に残り、
    # しかも引用が実物と1字でも違えば免除は効かない。
    exempt = dict(re.findall(r"(?m)^phase 5: commit ([0-9a-f]{40}) is another session's :: (.+)$",
                             obst))
    mine = []
    for h, s in rows[:ids.index(adds[0]) + 1]:
        # 免除は「別 session のもの」のためにある。この計画の subject の形を持つ commit は
        # 形で自分のものと決まるので免除できない ── ここを通すと、1 Phase を2本に割って
        # 片方を「別 session の」と書いて外し、残る1本で tag を満たす、が通ってしまう。
        # 免除が効かなければその Phase の tag が2本になり、1本ずつの判定が赤にする。
        if exempt.get(h) == s and not re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase [0-5]\)$", s):
            continue
        paths = zsplit(subprocess.run(["git", "show", "-z", "--name-only", "--format=", h],
                                      capture_output=True, text=True).stdout)
        if any(ours(q) for q in paths):
            # 持ち分を1つでも触っていれば この計画の commit。載せた path も一緒に
            # 持ち帰る ── `any` で分類するだけでは、正しい subject の commit に
            # 無関係な file を混ぜても、どちらの commit 検査も見ていない。何が余分かは
            # subject の phase 番号が決まってから、その Phase の Targets で判定する。
            mine.append((h, s, paths))
    return mine, None

def plan_frozen(tags):
    """Phase 0 の commit から HEAD まで、計画 file が1 byte も動いていないこと。
    Global Constraints の1番は「走行中にこの計画 file を書き換えない」と言うが、
    未 commit の変更しか見ない検査ではそれを見たことにならない ── 書き換えて
    commit すれば、計画 file は Phase 0 の Targets なので commit 検査も素通りする
    (持ち分の中に在るため)。だから blob そのものを Phase 0 と HEAD で比べる。
    直す道は計画の編集ではなく、`_dev/plan/doc-ops-skill.observed.md` への記録か
    owner へ返すこと ── それも Global Constraints の1番に書いてある。"""
    PLAN = "_dev/plan/doc-ops-skill.md"
    p0 = (tags.get("0") or [None])[0]
    if p0 is None:
        return []      # phase 0 の commit が無いことは、この上の検査が既に赤にしている
    got = []
    for ref in (f"{p0}:{PLAN}", f"HEAD:{PLAN}"):
        r = subprocess.run(["git", "show", ref], capture_output=True, text=True)
        if r.returncode:
            return [f"`git show {ref}` failed, so it cannot be shown that the plan file was "
                    "left alone during the run"]
        got.append(r.stdout)
    if got[0] != got[1]:
        return [f"{PLAN} at HEAD is not what the phase 0 commit ({p0}) holds, so the plan was "
                "edited during the run. The Global Constraint keeps it frozen: record what "
                "happened in _dev/plan/doc-ops-skill.observed.md, or take it to the owner"]
    return []

@label("COMMITS-OK")
def _():
    # Global Constraints の「commit message は英語、1行目は `<type>(doc-ops): <what>`」を
    # 実際に見る唯一の検査。この時点では Phase 5 自身の commit がまだ無いので対象は
    # Phase 0〜4 の5本 ── Phase 5 の commit は、打った直後に下の最終 step が同じ判定を
    # 単体で走らせて見る。
    mine, err = commit_range()
    if err:
        return [err]
    # decisions の下で この走行の commit に載ってよいのは、`LEDGER-GREW` が名指した
    # 2件だけ。`LEDGER-GREW` が1件に絞れていなければ空 ── そちらが既に赤なので、
    # ここで prefix ごと通して逃がすことはしない。
    records = {q.as_posix() for q in (state.get("unit"), state.get("relation")) if q is not None}
    out, tags = [], {}
    for h, s, paths in mine:
        m = re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase ([0-5])\)$", s)
        if m is None:
            out.append(f"commit {h[:8]} touches this plan's Targets but its subject is not "
                       f"`<type>(doc-ops): <what> (phase N)`: {s!r}. If it is another session's, "
                       f"confirm with `git show --stat {h[:8]}` and write "
                       f"\"phase 5: commit {h} is another session's :: {s}\" as its own line in "
                       "_dev/plan/doc-ops-skill.observed.md")
        elif nonenglish(s):
            out.append(f"commit {h[:8]}: subject is not English ({nonenglish(s)}): {s!r}")
        else:
            okd = observed_adds(m.group(1))
            stray = [q for q in paths
                     if not in_phase(q, m.group(1), records) and q not in okd]
            if stray:
                lab = OBSERVED_LABELS.get(m.group(1), ())
                how = (f"write the \"phase {m.group(1)}: added <path> (found by "
                       f"{'|'.join(lab)})\" line in _dev/plan/doc-ops-skill.observed.md and "
                       "commit it alongside" if lab else
                       f"note that phase {m.group(1)} has no \"When it does not work\" route "
                       "that adds a path, so no observed.md line can exempt one here -- that is "
                       "a hole in the plan, stop and take it to the owner")
                out.append(f"commit {h[:8]} ({s!r}) carries {len(stray)} path(s) that are not in "
                           f"phase {m.group(1)}'s Targets: {sorted(stray)[:5]}. The Commit section "
                           "says each phase stages only its own Targets -- split them out into "
                           "the commit of the phase that owns them, or, if this phase's \"When it "
                           f"does not work\" sent you here, {how}")
            tags.setdefault(m.group(1), []).append(h[:8])
    if not out:
        # 件数では足りない ── 「5本以上」なら、Phase 2 を2本に割って Phase 3 を打ち忘れても
        # 通るし、条件を満たす外来 commit が欠けた1本の身代わりにもなる。Phase ごとに1本。
        found = {k: v for k, v in sorted(tags.items())}
        if set(tags) != {str(i) for i in range(5)} or any(len(v) > 1 for v in tags.values()):
            out.append(f"the plan's commits are not one per phase: {found}, expected exactly one "
                       "subject tagged (phase 0) through (phase 4). Fold a split phase into one "
                       "commit with `git commit --amend`")
        out += plan_frozen(tags)
    return out

def shell(name, cmd):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-2000:]}{r.stderr[-2000:]}"]

shell("LEDGER-OK", "python3 scripts/check_decision_records.py")

@label("FINAL-CHECK-OK")
def _():
    # Phase 0 の `CHECK-OK` と同じ迂回路を持つ ── 片方だけが `scripts/check.py` の不在を
    # 吸収すると、Phase 0 が4段で緑になった走行がここで必ず赤になる。4段は
    # `scripts/check.py:16-19` の逐語。
    STAGES = [[sys.executable, "scripts/render_harness.py", "--check"],
              [sys.executable, "scripts/skillctl.py", "validate", "--all"],
              [sys.executable, "scripts/check_decision_records.py"],
              [sys.executable, "-m", "unittest", "discover", "-s", "tests"]]
    runs = ([[sys.executable, "scripts/check.py"]]
            if pathlib.Path("scripts/check.py").is_file() else STAGES)
    out = []
    for cmd in runs:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            out.append(f"{' '.join(cmd[1:])} exited {r.returncode}\n"
                       f"{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return out

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
PY
```
期待: exit 0 で、stdout が `SUBS-EXACT NO-LIVE-OLD-PATH DOCOPS-SELF-CONTAINED WALKER-STILL-OK RIKA-CLEAN-FINAL GLOBAL-SHAPE-FINAL SYMLINK-OK LEDGER-GREW OBSERVED COMMITS-OK LEDGER-OK FINAL-CHECK-OK` の12語ちょうど(`RIKA-CLEAN-FINAL` と `GLOBAL-SHAPE-FINAL` は Phase 2・Phase 3 が立てた状態を終了時にもう一度見る ── この計画は走行中の別 session の commit を許しているので、立てただけでは終了時の状態を保証しない)(最後を `CHECK-OK` と呼ばないのは、Phase 0 の `CHECK-OK` が新 unit の `confirmation` で必須になるため ── 同じ名前だと「必須かつ禁止」になる)。`LEDGER-GREW` の中に out_of_scope(「/grok-ops や /herdr-ops 本体の改修はしない」)の機械検査が入っている ── tree hash は path 込みなので、rename も空 file の追加も見える。`LEDGER-GREW` は `state` に新 unit と新 relation を置き、`OBSERVED` がそれを読んで「観測 file が名指したのは**その**record か」を照合する。順序があるので、この2つは同じ process の中でこの順に置く。この顔ぶれと順番は block 末尾が `WANT` と突き合わせるので、検査を1つ書き落とせば(他が全部緑でも)exit 1 になる ── 人が語数を数える必要はない。

**commit 後の最終確認。** 上の `COMMITS-OK` が走った時点では、この Phase の commit がまだ無い ── そのままでは最後の1本だけが誰にも読まれずに残る(Commit 節)。Validation block 全体の再実行は代わりにならない: `SUBS-EXACT` は HEAD と比べる検査なので、commit 後は HEAD が新しい姿になって必ず赤になる。だから **commit を打った直後に、範囲の判定だけを単体で**走らせる。判定は `COMMITS-OK` と同じで、違うのは下限が5本ではなく6本(Phase 0〜5 が各1本)であることだけ:

```bash
cd ~/harness/agent-harness
python3 - <<'PY'
import pathlib, re, subprocess, sys

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]

def nonenglish(s):
    """英語でない**字**を返す。Language policy が英語と定める面の判定はこれ1本で行う。
    CJK だけを弾く検査だと、accent 付きの仏語も Cyrillic も英語として通る ──
    `feat(doc-ops): deplacer les regles` の e に accent を付けた形で実測済み。
    **決めないこと**: 「英語である」ことは決めない。上の例から accent を外した
    `feat(doc-ops): deplacer les regles` は ASCII の字母だけなので、この関数は空を返す。
    言語の判定は決定不能なので塞がない ── この repo で現に起きるのは日本語混入で、
    それはここで捕まる。Global Constraints の1つ目に同じ限界を書いてある。
    見るのは ASCII の外の**文字**で、`—` `…` `→` `·` のような約物は弾かない
    (実測: docs/decisions/ の33 file が非 ASCII 約物を持ち、そのうち字母まで持つのは
    日本語が残る旧 file だけ ── Language policy は forward-only なのでそれで正しい)。
    Latin 字母で書かれた非英語は機械では分けられない ── そこはこの検査の外。"""
    return sorted({c for c in s if ord(c) > 127 and c.isalpha()})

BASE = "_dev/plan/doc-ops-skill.baseline.txt"
OURS = ("skills/doc-ops/", "skills/rika-chan/", "harness/global/CLAUDE.md",
        "harness/global/reference/doc-governance-detail.md", "registry.toml",
        "scripts/skillctl.py", "scripts/check_decision_records.py",
        # `tests/` ではなく この1本。Targets が挙げる test file はこれだけなので、
        # dir ごと持ち分にすると、無関係な test を載せた commit が巻き添えの検査を
        # 抜ける(そして別 session の test 変更が この計画のものと判定される)。
        "tests/test_skillctl.py",
        "harness/generated/AGENTS.md", "docs/decisions/README.md",
        "docs/decisions/relations/README.md", "docs/STATUS.md", "_dev/plan/doc-ops-skill")

def ours(q):
    """path `q` がこの計画の持ち分か。`/` で終わる entry だけを prefix として扱う
    ── 全部を prefix にすると `harness/global/CLAUDE.md.bak` を触った別 session の
    commit が この計画のものと判定され、subject の形が違うので赤になる(実測で
    `startswith` が True を返した)。`_dev/plan/doc-ops-skill` だけは、この1本から
    `.md` `.observed.md` `.subs.py` `.baseline.txt` が生えるので prefix のまま。"""
    STEM = "_dev/plan/doc-ops-skill"
    return any(q.startswith(x) if x.endswith("/") else q == x for x in OURS if x != STEM) \
        or q == STEM or q.startswith(STEM + ".")

# Phase ごとの Targets。Global Constraints は「その Phase の Targets に挙げた path だけを
# `git add` する」と言っているので、判定も Phase ごとに持つ ── 全 Phase の和で見ると、
# ある Phase の commit に別の Phase の Target を混ぜても通ってしまう(和の中に在るため)。
# `/` で終わる entry だけが prefix。`git mv` は移動元も移動先も `--name-only` に出るので、
# Phase 1 には移動**元**の4 path も入れる。`_dev/plan/doc-ops-skill.md` は Phase 0 だけ
# ── 走行中に計画を書き換えないという Global Constraint は、ここと、その下の
# 「Phase 0 の commit 以降 計画 file が動いていない」検査の2つで見る。
PHASE_TARGETS = {
    "0": ("_dev/plan/doc-ops-skill.baseline.txt",
          "_dev/plan/doc-ops-skill.baseline.records.txt",
          "docs/TODO.md", "_dev/plan/doc-ops-skill.md"),
    # Phase 1 に `observed.md` は無い ── この Phase の「When it does not work」は label を
    # 1つも名指しておらず、`OBSERVED_LABELS` にも載らないので、書く道が計画に無い。
    # `skills/doc-ops/reference/` を prefix で持つと7 file 目が commit に載っても
    # 素通りするので、6 file を1つずつ書く(`BYTE-IDENTICAL-4` が同じ顔ぶれを当てる)。
    "1": ("skills/doc-ops/SKILL.md",
          "skills/doc-ops/reference/doc-sync.md",
          "skills/doc-ops/reference/check_six_roles.py",
          "skills/doc-ops/reference/list_six_role_targets.py",
          "skills/doc-ops/reference/doc-governance-detail.md",
          "skills/doc-ops/reference/six-role-rules.md",
          "skills/doc-ops/reference/scaffold.md",
          "skills/rika-chan/reference/doc-sync.md",
          "skills/rika-chan/reference/check_six_roles.py",
          "skills/rika-chan/reference/list_six_role_targets.py",
          "harness/global/reference/doc-governance-detail.md",
          "registry.toml", "scripts/skillctl.py", "tests/test_skillctl.py"),
    "2": ("skills/rika-chan/SKILL.md", "skills/rika-chan/reference/repo-shape.md",
          "skills/rika-chan/reference/repo-docs.md",
          "skills/rika-chan/reference/supersession.md",
          "skills/rika-chan/reference/verification.md",
          "skills/rika-chan/reference/detector_rules.py",
          "skills/rika-chan/reference/detectors.md",
          "skills/rika-chan/reference/detect.sh",
          "skills/rika-chan/reference/fleet_survey.py",
          "skills/rika-chan/reference/shape_gate.py",
          "_dev/plan/doc-ops-skill.observed.md"),
    "3": ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md"),
    "4": ("skills/doc-ops/scripts/mark_ran.py",
          "skills/rika-chan/reference/doc_ops_gate.py",
          "skills/doc-ops/SKILL.md", "skills/rika-chan/SKILL.md",
          "_dev/plan/doc-ops-skill.observed.md"),
    "5": ("docs/decisions/README.md", "docs/decisions/relations/README.md",
          "scripts/check_decision_records.py", "skills/rika-chan/reference/runtime.md",
          "docs/STATUS.md", "skills/doc-ops/reference/doc-sync.md",
          "skills/doc-ops/reference/doc-governance-detail.md",
          "skills/doc-ops/reference/six-role-rules.md",
          "skills/doc-ops/reference/scaffold.md",
          "skills/doc-ops/reference/check_six_roles.py",
          "_dev/plan/doc-ops-skill.subs.py", "docs/decisions/units/",
          "docs/decisions/relations/", "_dev/plan/doc-ops-skill.observed.md",
          "docs/TODO.md"),
}

# 記録**そのもの**の綴りで閉じる。directory ごと(`docs/decisions/relations/`)で閉じると、
# その directory に同居する `README.md` まで record 扱いになり、それは Phase 5 が
# 明示の Target として書き換える file なので(`SUBS` の21 entry の1つ)、下の
# `q in records` に当たらず**自分の commit が赤になる**(実測で出た)。record は
# `units/d-*.md` と `relations/r-*.md` で、README はどちらでもない。
RECORD_PREFIX = ("docs/decisions/units/d-", "docs/decisions/relations/r-")

def in_phase(q, n, records=()):
    """path `q` が Phase `n`(文字列)の Targets に在るか。`ours` と同じ prefix 規則。
    ただし decisions の記録 2 綴り(`units/d-`・`relations/r-`)だけは prefix で通さない ── 通すと、この走行の commit に
    別 session の record を何件でも載せられてしまう(`LEDGER-GREW` は自分のもの以外を
    stderr の note に流すだけで赤にしない。それは「他 session を邪魔しない」ための扱いで、
    「他 session の record をこちらの commit に載せてよい」という意味ではない)。ここを
    通れるのは `records` が名指した**この走行の unit と relation** だけ。"""
    if q.startswith(RECORD_PREFIX):
        # Phase 5 以外はそもそも decisions を触らない ── `records` を全 Phase に効かせると、
        # 例えば Phase 1 の commit にこの走行の unit を混ぜても通ってしまう(実測で出た)。
        return n == "5" and q in records
    return any(q.startswith(x) if x.endswith("/") else q == x
               for x in PHASE_TARGETS.get(n, ()))

# `(found by <LABEL>)` の `<LABEL>` は任意の全大文字語ではない。Global Constraints の1番は
# 「その Phase の『When it does not work』がその path の**見つけ方**を名指しているときに限り
# 許す」と書いている ── 名指しているのは Phase 2 の `RIKA-CLEAN` と Phase 5 の
# `NO-LIVE-OLD-PATH` の2つだけで、他の Phase にこの道は無い。label の綴りを機械が決めないと、
# `(found by ANYTHING)` と1行書くだけで任意の path が Targets の外から commit に載る。
OBSERVED_LABELS = {"2": ("RIKA-CLEAN",), "5": ("NO-LIVE-OLD-PATH",)}
# 免除は label だけでなく **path の範囲**でも閉じる。path 側の pattern は空白を含む path も
# 通すので(この repo に空白入りの tracked path が実在する)、label を正しく書いた行でも、
# その label が走査しない面の path を名指せば免除が効いてしまう。
# `RIKA-CLEAN` が見るのは `skills/rika-chan/` だけ、`NO-LIVE-OLD-PATH` は凍結記録を見ない ──
# その外の path を「その label が見つけた」と書いた行は、書いてある内容が偽。out_of_scope の
# lane は Phase 5 の「When it does not work」が**止めて owner に返す**と決めた先なので、
# どの label でも免除にならない。
OBSERVED_SCOPE = {"2": ("skills/rika-chan/",), "5": None}   # None = 下の2つを除く全面
OUT_OF_SCOPE = ("skills/grok-ops/", "skills/herdr-ops/",
                "contracts/grok-ops", "contracts/herdr-ops")
FROZEN_PREFIX = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
                 "docs/archive/", "_dev/plan/", ".worktrees/")
# Phase 3 が byte 単位で形を決めた2 file。`TRIGGER-EXACT` と `GLOBAL-SHAPE-OK` が
# `harness/global/CLAUDE.md` を、`RENDER-OK` が `harness/generated/AGENTS.md` を
# 「Phase 3 の出力そのもの」として固定しているので、あとの Phase が免除で触ると、
# 固定を確かめた検査はもう走らない(`AGENTS.md` は `render_harness.py` の生成物でも
# あり、直し方は手で書き換えることではなく render をやり直すこと)。この2つに
# `NO-LIVE-OLD-PATH` が当たったら、それは Phase 3 の出力が間違っているということ
# ── 計画の穴として owner に返す先で、1行書いて通す先ではない。
PHASE3_FIXED = ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md")

def observed_scope_ok(n, q):
    if q.startswith(OUT_OF_SCOPE) or q.startswith(FROZEN_PREFIX) or q in PHASE3_FIXED:
        return False
    allow = OBSERVED_SCOPE.get(n)
    return allow is None or q.startswith(allow)

def observed_adds(n):
    """その Phase について `observed.md` が「Targets の外に足した」と記録した path の集合。
    Global Constraints の1番は、計画を書き換える代わりにこの1行を書いて進む道を定めて
    いる(行の形は各 Phase の「When it does not work」が逐語で決めている)。静的な
    `PHASE_TARGETS` だけで見ると、その道を通った正しい走行の commit が必ず赤になる ──
    だから同じ1行を、commit の側でも免除として読む。任意の path を許す抜け道にはならない:
    行は `(found by <LABEL>)` まで含む形でしか読まれず、`<LABEL>` はその Phase について
    計画が名指した label(`OBSERVED_LABELS`)だけで、書いた事実が file に残る。"""
    labels = OBSERVED_LABELS.get(n, ())
    if not labels:
        return set()      # この Phase には「Targets の外に足す」道が計画に無い
    q = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    txt = q.read_text(encoding="utf-8") if q.is_file() else ""
    pat = re.compile(r"(?m)^phase %s: added (.+) \(found by (?:%s)\)$"
                     % (re.escape(n), "|".join(re.escape(x) for x in labels)))
    return {m.group(1) for m in pat.finditer(txt) if observed_scope_ok(n, m.group(1))}

def plan_frozen(tags):
    """Phase 0 の commit から HEAD まで、計画 file が1 byte も動いていないこと。
    Global Constraints の1番は「走行中にこの計画 file を書き換えない」と言うが、
    未 commit の変更しか見ない検査ではそれを見たことにならない ── 書き換えて
    commit すれば、計画 file は Phase 0 の Targets なので commit 検査も素通りする
    (持ち分の中に在るため)。だから blob そのものを Phase 0 と HEAD で比べる。
    直す道は計画の編集ではなく、`_dev/plan/doc-ops-skill.observed.md` への記録か
    owner へ返すこと ── それも Global Constraints の1番に書いてある。"""
    PLAN = "_dev/plan/doc-ops-skill.md"
    p0 = (tags.get("0") or [None])[0]
    if p0 is None:
        return []      # phase 0 の commit が無いことは、この上の検査が既に赤にしている
    got = []
    for ref in (f"{p0}:{PLAN}", f"HEAD:{PLAN}"):
        r = subprocess.run(["git", "show", ref], capture_output=True, text=True)
        if r.returncode:
            return [f"`git show {ref}` failed, so it cannot be shown that the plan file was "
                    "left alone during the run"]
        got.append(r.stdout)
    if got[0] != got[1]:
        return [f"{PLAN} at HEAD is not what the phase 0 commit ({p0}) holds, so the plan was "
                "edited during the run. The Global Constraint keeps it frozen: record what "
                "happened in _dev/plan/doc-ops-skill.observed.md, or take it to the owner"]
    return []

QUESTION = ("Where should the six governance roles live, now that rika-chan carries them "
            "and global CLAUDE.md defines them?")
TODO_LINE = ("- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a "
             "doc-ops skill.")
# 引用が本文のどこかに在るだけでは足りない ── この計画の問いを引いただけの別の新 unit が、
# commit から落ちた本物の身代わりになる。`LEDGER-GREW` と同じ見方で名指す: `- question:` の
# 値が逐語一致で、`- choice:` が計画の固定した3句を全部持つこと。
CHOICE_MUST = ("the six governance roles move to skills/doc-ops",
               "harness/global/CLAUDE.md keeps only the trigger line",
               "rika-chan keeps only the frontmatter hook")

def head_text(q):
    r = subprocess.run(["git", "show", f"HEAD:{q}"], capture_output=True, text=True)
    return None if r.returncode else r.stdout

def head_list(prefix):
    r = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD", prefix],
                       capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if x.endswith(".md")]

def rec_fields(text):
    """decisions record の `- key: value` を field にする(`LEDGER-GREW` の `fields` と同じ形)。"""
    out, cur = {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^- ([a-z-]+): ?(.*)$", line)
        if m: cur = m.group(1); out[cur] = m.group(2)
        elif cur is not None: out[cur] += "\n" + line
    return out

# 名指しは question の逐語一致だけで行う。choice で絞り込むと、同じ問いを引用した
# 2件目が「条件に合わない」として落ち、`len(units) == 1` が成り立ったまま緑になる
# ── 問いはこの計画が逐語で固定した1本なので、2件在ることは重複であって別件ではない。
def is_this_runs_unit(q):
    return rec_fields(head_text(q)).get("question", "").strip() == QUESTION

bad = []
# 数えるのは**基線より後に増えた** record だけ。HEAD の全 unit を数えると、基線の時点で
# 既に同じ問いを引用している unit が1件でも在る branch では、この走行が正しく1件書いても
# 2件と数えて赤になる ── 新旧の別は Phase 0 の `baseline.records.txt` が持っている
# (`LEDGER-GREW` も同じ file の差集合で新 record を特定する)。
recs = head_text("_dev/plan/doc-ops-skill.baseline.records.txt")
if recs is None:
    bad.append("_dev/plan/doc-ops-skill.baseline.records.txt is not readable at HEAD, so the "
               "records this run added cannot be told from the ones that were already there")
    recs = ""
was_recs = set(recs.splitlines())
units = [q for q in head_list("docs/decisions/units/")
         if f"units/{pathlib.Path(q).name}" not in was_recs and is_this_runs_unit(q)]
rels = []
if len(units) == 1:
    stem = pathlib.Path(units[0]).stem
    rels = [q for q in head_list("docs/decisions/relations/")
            if f"relations/{pathlib.Path(q).name}" not in was_recs
            and re.search(rf"(?m)^- subject: *{re.escape(stem)} *$", head_text(q) or "")]
# commit 検査に渡す「decisions の中でこの走行が載せてよい path」。1件に絞れていなければ
# 空 ── そのときは下の件数判定が既に赤なので、commit 側で重ねて逃がさない。
records = set(units + rels) if len(units) == 1 and len(rels) == 1 else set()

r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                   capture_output=True, text=True)
adds = r.stdout.split()
if len(adds) != 1:
    bad.append(f"{len(adds)} commits add {BASE}, expected 1, so the range cannot be bounded")
else:
    r = subprocess.run(["git", "log", "--format=%H\x1f%s"], capture_output=True, text=True)
    rows = [l.split("\x1f", 1) for l in r.stdout.splitlines() if "\x1f" in l]
    ids = [a for a, _ in rows]
    if adds[0] not in ids:
        bad.append(f"the commit that added {BASE} is not an ancestor of HEAD")
    else:
        obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
        obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
        # 免除は subject を**逐語で引用**させる。sha だけの行だと、自分の不出来な commit の
        # sha を写すだけで判定を黙らせられる ── 引用が要れば、何を免除したのかが file に残る。
        exempt = dict(re.findall(r"(?m)^phase 5: commit ([0-9a-f]{40}) is another session's :: (.+)$",
                                 obst))
        mine = []
        for h, s in rows[:ids.index(adds[0]) + 1]:
            if exempt.get(h) == s and not re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase [0-5]\)$", s):
                continue
            paths = zsplit(subprocess.run(["git", "show", "-z", "--name-only", "--format=", h],
                                          capture_output=True, text=True).stdout)
            if any(ours(q) for q in paths):
                mine.append((h, s, paths))
        tags = {}
        for h, s, paths in mine:
            m = re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase ([0-5])\)$", s)
            if m is None:
                bad.append(f"commit {h[:8]} touches this plan's Targets but its subject is not "
                           f"`<type>(doc-ops): <what> (phase N)`: {s!r}")
            elif nonenglish(s):
                bad.append(f"commit {h[:8]}: subject is not English ({nonenglish(s)}): {s!r}")
            else:
                okd = observed_adds(m.group(1))
                stray = [q for q in paths
                         if not in_phase(q, m.group(1), records) and q not in okd]
                if stray:
                    lab = OBSERVED_LABELS.get(m.group(1), ())
                    how = (f"'phase {m.group(1)}: added <path> (found by {'|'.join(lab)})'"
                           if lab else
                           f"any observed.md line -- phase {m.group(1)} has no route in the plan "
                           "that adds a path outside its Targets")
                    bad.append(f"commit {h[:8]} ({s!r}) carries {len(stray)} path(s) that are not "
                               f"in phase {m.group(1)}'s Targets and are not recorded as "
                               f"{how} in observed.md: {sorted(stray)[:5]}")
                tags.setdefault(m.group(1), []).append(h[:8])
        if not bad:
            found = {k: v for k, v in sorted(tags.items())}
            if set(tags) != {str(i) for i in range(6)} or any(len(v) > 1 for v in tags.values()):
                bad.append(f"the plan's commits are not one per phase: {found}, expected exactly "
                           "one subject tagged (phase 0) through (phase 5)")
            bad += plan_frozen(tags)

# commit 検査が見るのは「載っている path が正しいか」だけで、**載せ忘れ**はそこに出ない
# ── Validation が全部緑でも、その変更が index に入っていなければ commit には載らない。
# 走り終えた時点で、この計画の持ち分に未 commit の変更(追跡外の新 file も含む)が1つも
# 無いことを見る。他 session の path は素通し ── この計画の責任の外。
raw = subprocess.run(["git", "status", "--porcelain", "-z"],
                     capture_output=True, check=True).stdout.split(b"\0")
left, i = [], 0
while i < len(raw):
    rec = raw[i].decode(); i += 1
    if not rec: continue
    xy, path = rec[:2], rec[3:]
    if "R" in xy or "C" in xy:
        if i < len(raw) and raw[i]:
            src = raw[i].decode(); i += 1
            if ours(src): left.append(src)
    if ours(path): left.append(path)
if left:
    bad.append("this plan's paths still carry uncommitted changes after the phase 5 commit: "
               + ", ".join(sorted(set(left))) + " -- each phase's work belongs in that phase's "
               "commit, so either it was never staged or something was edited afterwards")

# 上の掃き出しは `ours()` を使うので、`docs/TODO.md` と `docs/decisions/units|relations/` は
# 見ていない ── その3つは、外来 commit をこの計画のものと読まないために `OURS` から
# **わざと**外してある(そこの注記)。だからその3つは、掃き出しではなく **HEAD に在るか**で
# 見る。`LEDGER-GREW` も `OBSERVED` も作業 tree の file を見て緑になるので、staging し忘れれば
# 「検証は緑、commit には無い」が成り立ってしまう。ここは commit の側から数え直す。
if len(units) != 1:
    bad.append(f"HEAD holds {len(units)} decisions units that are new since the phase 0 baseline "
               f"and carry this plan's question verbatim, expected 1: {units} -- the unit this run "
               "wrote is not in any commit, or the same question was written twice")
else:
    # 1件に絞れたあとで、**どちらに決めたか**を HEAD の側でも当てる(絞り込みに使わない)。
    c = rec_fields(head_text(units[0])).get("choice", "")
    for phrase in CHOICE_MUST:
        if phrase not in c:
            bad.append(f"{units[0]} at HEAD: choice does not contain {phrase!r}, so the committed "
                       "unit names the places without saying which way the decision went")
    if len(rels) != 1:
        bad.append(f"HEAD holds {len(rels)} relations new since the baseline whose subject is "
                   f"{pathlib.Path(units[0]).stem}, expected 1: {rels} -- the relation this run "
                   "wrote is not in any commit")
    else:
        # `subject` で1件に絞れただけでは、**載った record が正しい**ことにならない。
        # `LEDGER-GREW` が読むのは作業 tree なので、正しい姿を tree に置いたまま別の姿を
        # stage すれば、あちらは緑・こちらは「ちょうど1件」で、両方とも通ってしまう。
        # 残りの field を HEAD の側で読み直す。`confirmation` の36 label も**ここで数え
        # 直す** ── 下の「tree と HEAD が1 byte 違わない」は *今この瞬間* の同一性でしか
        # なく、`LEDGER-GREW` が読んだあとに disk の record を書き換えてその姿で commit
        # すれば、tree も HEAD もその書き換えた姿で一致するので、あちらの判定はもう
        # この record について何も言っていない。36 の顔ぶれは Phase 5 の Validation が
        # 持つ `want_labels` と同じ並びを写したもので、片方だけを直せばここが赤になる。
        uf5 = rec_fields(head_text(units[0]))
        WANT36 = ["PRECONDITION-CLEAN", "CLEAN", "SELFTEST-1-OK",
                  "SELFTEST-2-OK", "CHECK-OK", "BASELINE-OK",
                  "RECORDS-OK", "TODO-PLANTED", "BYTE-IDENTICAL-4",
                  "EXTRACTS-VERBATIM", "SKILLMD-OK", "REGISTRY-OK",
                  "VALIDATE-OK", "HOOKS-TEST-HOOKS", "HOOKS-TEST-UNEXPECTED",
                  "HOOKS-TEST-OTHER", "SKILLCTL-TESTS-OK", "RIKA-CLEAN",
                  "REPOSHAPE-EXACT", "STEPS-RENUMBERED", "CODE-UNCHANGED",
                  "NO-COLLATERAL", "TESTS-OK",
                  "TRIGGER-EXACT", "NO-ROLE-NAMES", "NO-RIKA-MENTION",
                  "GLOBAL-SHAPE-OK", "RENDER-OK", "BUDGET-OK",
                  "RENDER-TESTS-OK", "MECHANISM-OBSERVED", "HOOKS-DECLARED",
                  "HOTPATH-MARK", "RIKA-VOCAB-OK", "SKILLS-DELTA-DOC-OPS",
                  "VALIDATE-ALL-OK"]
        if len(set(WANT36)) != 36:
            bad.append(f"this check's own label list holds {len(set(WANT36))} distinct names, "
                       "not 36, so it cannot decide the confirmation field")
        got36 = set(re.findall(r"[A-Z][A-Z0-9-]+", uf5.get("confirmation", "")))
        if got36 != set(WANT36):
            bad.append(f"{units[0]} at HEAD: the capitalised tokens in confirmation are not "
                       f"exactly the Phase 0-4 labels. missing {sorted(set(WANT36) - got36)}, "
                       f"unexpected {sorted(got36 - set(WANT36))}")
        rf = rec_fields(head_text(rels[0]))
        if rf.get("type", "").strip() != "supersedes":
            bad.append(f"{rels[0]} at HEAD: type is {rf.get('type')!r}, expected 'supersedes'")
        if rf.get("object", "").strip() != "d-ah-20260918-004":
            bad.append(f"{rels[0]} at HEAD: object is {rf.get('object')!r}, "
                       "expected d-ah-20260918-004")
        for q in (units[0], rels[0]):
            head = head_text(q) or ""
            if "model=" not in rec_fields(head).get("provenance", ""):
                bad.append(f"{q} at HEAD: the provenance field has no model=, which "
                           "check_decision_records.py requires of every record")
            foreign = [(l.strip()[:80], nonenglish(l))
                       for l in head.splitlines() if nonenglish(l)]
            if foreign:
                bad.append(f"{q} at HEAD: the record carries non-English lines, which the "
                           f"Language policy forbids in a governance ledger (line, the "
                           f"non-English letters in it): {foreign[:3]}")
            live = pathlib.Path(q)
            if not live.is_file():
                bad.append(f"{q} is in a commit but gone from the working tree, so the record "
                           "every worktree check read is not there any more")
            elif live.read_text(encoding="utf-8") != head:
                bad.append(f"{q} on disk is not what HEAD holds, so LEDGER-GREW read one form "
                           "of the record and another got committed -- decisions records are "
                           "append-only and the committed form is the one that counts")

todo = head_text("docs/TODO.md")
if todo is None:
    bad.append("docs/TODO.md is not readable at HEAD")
elif TODO_LINE in todo:
    bad.append("the completed TODO line is still in docs/TODO.md at HEAD, so phase 5's edit to it "
               "was validated in the worktree but never committed")
elif len(adds) == 1:
    # 不在だけでは片側しか見ていない ── `docs/TODO.md` は `ours()` の外なので、この計画の
    # commit がこの file について stage した姿は誰も逐語で見ていない。P1 の行を消しつつ
    # 他の行も書き換えた blob は、ここまでの検査を全部通る。基線 commit の姿と引き比べ、
    # **消えた行がちょうどその1行**であることを見る。足された行は見ない ── 他 session が
    # 日次でここに追記するのは想定内で、それがこの file を `ours()` から外した理由そのもの。
    import difflib
    was = subprocess.run(["git", "show", f"{adds[0]}:docs/TODO.md"],
                         capture_output=True, text=True)
    if was.returncode != 0:
        bad.append("docs/TODO.md is not readable at the baseline commit, so what this run "
                   "removed from it cannot be decided")
    else:
        gone = [l[2:] for l in difflib.ndiff(was.stdout.splitlines(), todo.splitlines())
                if l.startswith("- ")]
        if gone != [TODO_LINE]:
            bad.append("docs/TODO.md at HEAD drops lines other than the one this plan completes; "
                       f"removed {len(gone)} line(s): {[x[:80] for x in gone]}")
# HEAD を見るだけでは逆向き ── commit したあとに tree で行を戻しても誰も見ない。掃き出しは
# この file を `ours()` から外しているので、ここで tree の側も見る。見るのはこの計画が消した
# **その1行**だけ: 他 session が同じ file に足した未 commit の行はこの計画の責任の外で、
# それが理由で `ours()` から外してある。
live_todo = pathlib.Path("docs/TODO.md")
if not live_todo.is_file():
    bad.append("docs/TODO.md is gone from the working tree")
elif TODO_LINE in live_todo.read_text(encoding="utf-8"):
    bad.append("the completed TODO line is back in the working tree's docs/TODO.md, so what is "
               "on disk and what is committed disagree about phase 5's edit to it")

if bad:
    print("COMMITS-FINAL-OK failed:", file=sys.stderr)
    for b in bad:
        print("  " + b, file=sys.stderr)
    sys.exit(1)
print("COMMITS-FINAL-OK")
PY
```

期待: exit 0 で、stdout が `COMMITS-FINAL-OK` の1語ちょうど。この command は commit message の形だけでなく、**載せ忘れ**も見る ── この計画の持ち分に未 commit の変更が残って いないこと、そして `OURS` からわざと外した3つ(`docs/TODO.md` と decisions の2 dir)に ついては **HEAD の側から**、この計画の question を逐語で持つ unit がちょうど1件、その unit を subject に持つ relation がちょうど1件、`docs/TODO.md` から P1 の行が消えている ことを見る(作業 tree を見る `LEDGER-GREW` は staging し忘れても緑になるため)。1件に絞れた2つの record は、HEAD の姿で `type`/`object`/`provenance` の `model=`/全行が ASCII の外の字母を持たないことまで読み直し、`confirmation` の36 label を HEAD の側で数え直し、さらに **tree の姿が HEAD と1 byte 違わない**ことを見る ── 同一性は *今この瞬間* のものでしかないので(`LEDGER-GREW` のあとに disk を書き換えてその姿で commit すれば tree も HEAD もそろって嘘になる)、36 label は運ばれるのではなく HEAD で数え直す。`docs/TODO.md` は HEAD だけでなく tree にも P1 の行が戻っていないことを見て、さらに 基線 commit の姿と引き比べて **消えた行がその1行ちょうど**であることを見る(足された行は 他 session の日次追記として素通し ── この file を `OURS` から外した理由がそれ)。赤なら、直すのは commit message であって計画ではない ── `git commit --amend` で subject を `<type>(doc-ops): <what> (phase N)` の英語に直してから走らせ直す。1 Phase が既に2本に割れてしまっていた場合、`--amend` は tip の1本しか触れないので畳めない ── その2本が HEAD の直近2本なら `git reset --soft HEAD~2` で index に戻してから1本で commit し直す(可視条件: `git log --oneline -3` の上2本がその Phase の2本)。間に別 commit が挟まっている、または既に push 済みなら**止めて owner に返す**(まだ push していないので amend は安全。push 済みなら止めて owner に返す ── 可視条件: `git status` が `Your branch is ahead of` ではなく `have diverged` を出す)。`COMMITS-FINAL-OK` は Phase 5 の Validation が出す12語には入らない ── 走る時刻が違う別の command なので、新 unit の `confirmation` にも書かない。

**Escalation**: transcript の形(`~/.claude/projects/*/<session>.jsonl` の1行1 JSON、`type` と `message.content` と `timestamp`)は実測して書いたものなので、Claude Code 側が変えれば `invoked()` が0件を返し、正しい走行が赤になる。可視条件は「transcript 由来の赤だけが出て、marker も refusals.log の entry も貼り付けも揃っている」── そのときは `python3 -c "import json,sys;print(sorted(json.loads(open(sys.argv[1]).readline())))" <その jsonl>` で行の key を見る。形が変わっていればこれは計画の穴なので、検査を緩めて通すのではなく止めて owner に返す。観測2(rika-chan が doc-ops 無しで拒まれる)は別 session を要し、owner の手元でしか回らない。他のすべてを終え、`OBSERVED` 以外の全 label が緑になった時点で止め、owner に観測を依頼する。`git` が undo できない操作はこの Phase に無い。`skillctl install` は symlink を張るだけで、戻し方は **`skillctl.py rollback <transaction_id>`** ── `uninstall` という subcommand はこの script に無い(`skillctl.py:621-656` の parser が持つのは `inventory / validate / install / audit / rollback / adopt / adopt-state / doctor`)。この Phase は `install` を最大2回走らせる ── 手順2の `install doc-ops` と、手順4の precondition で `~/.claude/skills/rika-chan` が正本を指していなかったときの `install rika-chan --replace`。**別々の transaction** なので id も2つ在り、片方を戻してももう片方は戻らない。走らせた回ごとに控える。transaction id は `install` 自身が出す ── `skillctl.py install` の最後の行が `transaction=<id>`(`skillctl.py:691-692` の `if txid:` と `print`。`:683-689` は `manager.install(...)` の呼び出しそのもの)なので、走らせたときに控える。`audit` からは引けない: その行は `target` / `name` / `status` の3 field しか持たない(`skillctl.py:533-551`)。控え損ねた場合は `~/.local/state/agent-harness/transactions/*/manifest.json` のうち `operation` が `install`、`status` が `committed`、`actions[].dest` のどれかが `/doc-ops`(もう一方は `/rika-chan`)で終わる最新の1件がそれぞれ(`skillctl.py:272-278`・`361-431`)。

**When it does not work**: 観測3が役名で赤になったときは、赤が**貼り付けについて**か**走行の返りについて**かで道が分かれる。可視条件は message の頭 ── `observation 3 is still discussing the six roles` なら貼り付けの範囲の話なので、6役語彙の `pat` が当たっていない限り、**同じ走行の別の一続き**を貼り直せば済む(走行はやり直さない)。`what the session said after rika-chan was invoked names the six roles` なら走行の返りそのものが2語を持っているということで、貼り直しでは直らない ── まず Phase 2 の取りこぼしを疑って `RIKA-CLEAN` の stderr を読み直し、それでも file の側に6役の記述が無ければ、残るのは「普通の英語として2語が並んだ」場合で、これは機械には分けられない。**判定を緩めて通さず、その2語を含む発話を引用して owner に返す** ── 通すかどうかは owner の判断。`check_decision_records.py` が新 unit を弾いたら、弾いた field を名指すはずなので、その field を埋める(埋められない値は推測せず `UNKNOWN`)。`provenance` は `model=` を含まないと必ず弾かれる(`VERSIONED_PROVENANCE_KEYS`)。`new_decision.py` は record を検証してから file を作るので、弾かれた回は id を消費せず何も残さない ── そのまま直して再実行してよい。`skillctl install doc-ops` が既存の path で落ちたら `--replace` を付ける(`install` の option、`skillctl.py:631`)。`NO-LIVE-OLD-PATH` が見知らぬ file を出したら、それは上の22行の数え落としなので、同じ規則(path だけ直す)で直す ── 除外に逃がさない。**例外は `harness/global/CLAUDE.md` と `harness/generated/AGENTS.md` の2つ**で、ここに旧 path が生きていたら Phase 3 の出力が間違っているということ ── この Phase は触らない(Phase 3 の `TRIGGER-EXACT`・`GLOBAL-SHAPE-OK`・`RENDER-OK` が byte 単位で固定した形を、あとから免除で書き換えると、固定を確かめた検査がもう走らない。`AGENTS.md` は `render_harness.py` の生成物でもあり、直し方は手で書き換えることではない)。**止めて owner に返す**(可視条件: `NO-LIVE-OLD-PATH` の stderr がこの2 path のどちらかを出す)── 免除の行を書いても検査は読まない。計画の Targets 節は書き換えず、Global Constraints の1番の道を通る: `_dev/plan/doc-ops-skill.observed.md` に `phase 5: added <path> (found by NO-LIVE-OLD-PATH)` を1行書き、その path と `observed.md` を同じ commit に入れる。直した file は `SUBS` 表に無いが、`SUBS-EXACT` は `observed.md` の `phase 5: added <path> (found by <label>)` 行が名指した path を表の外の変更として許すので、その1行を書けば緑になる ── 表そのものは書き換えない。唯一の例外は out_of_scope が名指す lane(`/grok-ops`・`/herdr-ops` 本体)に属する file で、その場合も `FROZEN` を書き換えない ── この計画 file は Phase 5 の Targets に無く、`_dev/plan/` はこの Phase が「書き換えない」と宣言した prefix そのものなので、走行中に計画を書き換えるのは自分の制約を破ることになる。**止めて owner に返す**(可視条件: 出た file の path が `skills/grok-ops/`・`skills/herdr-ops/`・`contracts/grok-ops`・`contracts/herdr-ops` のいずれかで始まる)。`FINAL-CHECK-OK` は Phase 0 の `CHECK-OK` と同じ迂回路を持つ ── `scripts/check.py` が無ければ、その4段(`scripts/check.py:16-19` の逐語)を label の中で直接並べる。片方だけが不在を吸収すると、Phase 0 が4段で緑になった走行がここで必ず赤になるので、**両方に同じ迂回路を置いてある**。ここでも散文の側で command を差し替えてはいけない(block 末尾の `reg` が label の顔ぶれを見る)。`SYMLINK-OK` が別の実体を指していたら、その label が名指した skill について `python3 scripts/skillctl.py install <その skill 名> --replace` を走らせる ── skill 名を省いてはいけない。`install` は名前が空なら登録済みの**全 skill** を選ぶので(`skillctl.py` の `selected()`: `requested` が空なら `[self.skills[n] for n in sorted(self.skills)]`)、out_of_scope の grok-ops・herdr-ops まで張り直すことになる。`~/.claude/skills/<その名前>` は**手で消さない** ── 先に消すと skillctl の transaction が上書き前の姿を記録・退避できず、`rollback <transaction_id>` で戻せなくなる(Escalation が「戻せる」と言っている根拠がそこなので、手で消した時点でその主張が崩れる)。

---

## Phase の依存

Phase 0 → 1 → 2 → 3 → 4 → 5 の直列。

- 1 は 0 の後(sha256 の基線が要る)。
- 2 は 1 の後(消す節の行き先が先に在ること、かつ Phase 1 の `EXTRACTS-VERBATIM` が rika-chan 側の元 file をまだ読めること)。
- 3 は 1 の後(global から消える pointer の行き先)。
- 4 は 1 と 2 の後(Phase 1 が `skillctl.py` に `hooks` を通させ、両 SKILL.md が確定してから frontmatter を足す)。
- 5 はすべての後(移した file の中の pointer を直し、install し、doc-ops を実際に走らせて観測する)。
