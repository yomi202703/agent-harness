# rika-chan memory

main が走行前に読み、走行後にrepo固有の発見を書き足す。

## runtime と canonical

- `agent-harness` はClaude/Codex harnessのcanonical source。runtime skill directoriesはcanonical packageへのsymlinkで、編集元にしない。
- skillの `_dev/` はgitignoredなprotected on-disk state。STATUS/TODO/decisions/architecture/grill/planを掃除してもgit statusには出ない。bugs/とnarrative/はtracked。
- `~/.claude` は固定runtimeなのでworktreeを使わず、共有tree上の並走sessionと協調する。
- 並走sessionがindexや同じfileを触っている時は、そのsessionのcommitを待つか、自分のhunkだけをstageする。相手のWIPをclosing commitへ混ぜない。

## governance

- Ivyの四役は `skills/ivy/_dev/` 配下。問い木は `_dev/grill/`、settled planは `_dev/plan/`。
- root直下のgrill pathを現行pathと誤認しない。
- ただしharness自身の四役は別物で `docs/`(STATUS/TODO/decisions/)、問い木はroot直下の `_dev/grill/`。上の行はIvyの話で、rootのgrillはharnessにとっては現行パス。総合走行でここを読まないとownerの未決を踏む。2026-07-15、`_dev/grill/anywhere-agents-absorption.md` が自分のADRの事実誤認を名指ししていた。
- STATUSをcurrent truthとして、TODOの完了項目、削除済みtest参照、撤去済みUIの説明commentを追従させる。
- Deferred項目は「解除条件」だけでなく「症状の読み」も腐る。doc-syncでは書いてある因果をオラクルで一度疑う ── 特に「flaky」「稀に」「間に合わない」は、追えなかった時の仮説がそのまま台帳に居座った跡。
- 「複数の判定が全部false」を独立故障と読まない。gate構造(`if (made){...}` の連鎖)を読めば1件の失敗が連鎖しただけと分かることが多い。2026-07-15のe2e_tree「6項目が全false」がそれで、真因は待ち時間ではなく作成先が動くことだった。N本の待ちが同時に外れる仮説より、1つのgateが外れた仮説を先に置く。

## leak gate

- `leak_scan.sh --tracked` は `skills/work-report/template.xlsx` をDATAFILE warningにする。空templateなので保持する。
- detector自身のsynthetic secret fixtureには理由つき `leak-ok` を使う。home path fixtureは `/Users/user` などのplaceholderにする。
- HOMEPATHが出る典型は「guardやerrorの実出力をbugs/へ逐語で貼る」時。証拠として貼りたい気持ちがそのまま絶対パスを持ち込む。bugs/はtrackedなので、貼る前に `~` へ相対化する ── 主張が「根がHOMEだった」なら `~` で同じ意味が立ち、証拠価値は落ちない。2026-07-15に自分のcommitで実際に踏んだ。
- 走行の最後にもう一度 `--tracked` を回す。処置が入った後のpassまで見て初めてゲートを通したことになる。

## 並走rika-chan

- 同じrepoでrika-chanが二重に走ると、後発のdoc-syncが先発のSTATUS/TODOを書き直して項目を落とす。decisionsはappend-onlyが効いて無傷なので、失うのは毎回書き直す役(STATUS/TODO)だけ。
- 走行前に `git log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` で相手の生死を測る。commitが数十秒間隔で並ぶなら生きている。その時は二重走行の可否をownerに訊く。
- 「生きている」と「直前に終わった」を分ける。`rika-chan/memory:` は総合走行の最終段なので、それが最後の commit で数分空いていれば相手は完走済み。この時は訊くより走る方が良いが、対象を変える ── 済んだパスは自己skipし、相手が構造上見に行けない所だけを狙う。それは (a) 自分がこのsessionで入れた変更(相手のdoc-syncは自分のcommitを見られても、自分の判断の根拠は持たない)と (b) 自分だけが答えを持つDeferred項目。2026-07-15にこの形で走り、相手の3分後にleak 1件・em-dash 1件・死んだimport 1件・畳めるDeferred 1件を拾った。
- 二重走行で失うのは毎回書き直す役(STATUS/TODO)だけなので、この形の時はSTATUSを書き直さずTODOの当該項目だけを外す。全面rewriteに入らない。
- 四役docの言語は2026-07-17のLanguage policy(global CLAUDE.md)が契約: 台帳(STATUS/TODO/decisions/bugs/sources)の新規エントリは英語、人間向け(grill木/plan/ivy view/chat)は日本語。forward-onlyなので既存の日本語エントリは回帰ではなく現状 ── 一括英訳もしない。英語の新規台帳エントリを「英訳回帰」として日本語へ戻さないこと。

## Ivy touchpoints

- API契約は `skills/ivy/templates/ivy-serve.py` 冒頭、clientは `skills/ivy/templates/workbench.html`、不変条件と四役配置は `skills/ivy/CLAUDE.md` を一次にする。
- 端末は素のlogin shellだけを起こしclaudeはownerが打つ。完了glowはclientの `onBell`。server側の配線は持たない。
- 左サイドバーの検索はファイル名検索(scope=今のフォルダ)。全文grepへ戻すとscope既定HOMEで8s timeoutしゼロ件になる。
- ツリーと検索の「人の目で隠す」台帳は `<treeRoot>/.ivyignore`。UIは自分が書いた "/rel" 行だけを足し引きし、人が書いたパターンには触らない。
- `skills/ivy` 直下の `_proto-canvas.html` を入口とする `_canvas-*` / `_flow-edit` / `_moveable.min` / `_proto-reconcile.py` は、workbench/serveからの生きた配線を持たない閉じた島。到達性では孤児だが置換先を名指せないため、確信ゲートで保持する。
- file watcherは `/api/treeevents` と `watchTreeDir` のSSE 1本で最深directoryを追う。
- 実server依存のE2Eはgate外でChrome CDPを使う。server/templateを変えたら `:8090` と開いているbrowser tabをreloadする。
- 実ファイルを作るE2Eはツリー根を `window.IVY_ROOT`(CDPの addScriptToEvaluateOnNewDocument で navigate 前に注入・Chromeは about:blank で起こす)で使い捨てfixtureに固定し、触る前に根を照合して落ちる。素で開くと根はHOMEなので、固定しないE2Eは黙って人のHOMEに作る ── 実際に `~/.codex` へ作っていた。見本 = tests/e2e_tree.mjs。字面で捕まらないのでlintは無く、CLAUDE.mdの不変条件が唯一の入口。
- `.ivy/gate.sh` は repro_gate / mutate_gate / rebake_lint / residue_lint の4本。residue_lintはテストが残骸を残す字面(finallyを持つtry内のprocess.exit / HOME直下のmkdtemp)を落とす。使い捨てrootは `tmpdir()` 既定、under_homeを通す必要がある時だけ `~/.cache` へ。
- 刺し送信は自originのbase、刺しcard生成は `__ivyOpenStrikeCard` を辿る。

## maintenance gates

- runtime hook surfaceのdriftは `python3 scripts/harnessctl.py install --replace` でcanonicalから再設置し、`audit` と `doctor` の順で確認する。
- installがskill collisionで止まった時の典型は「runtimeが古いrender(絶対パス表記)+ `__pycache__` を持ち、canonicalはチルダ可搬形」。diffを読んで無害を確認してから `--replace`(transaction backupが残る)。2026-07-17にself-harnessで実発。
- このrepoは独立skill群の集合でrootのPython/Node manifestを持たない。deadcode検出器は候補抽出に使い、HTTP handler、parser callback、unittest lifecycleはframework到達点として保持する。
- registryからskillを外しても、両surfaceのsymlinkは残る。`--retire-legacy` は `~/.codex/skills`(退役したcodex置き場)専用で、registryから消えたskillを掃く経路ではない。手で落とす。improverの退役も同じ手作業だったはず。
- 承認済み計画の連続実行と一般の委譲は両方 `orchestrate`。`yolo` はownerの許可語でそこへ routes する ── skillではない。`.ivy/*.archive.md` に出る「完全yolo」「夜間yolo」はownerが語として使った跡で、撤去の残骸ではない。到達性で語のhitを残骸と読まない。
- probeの `missing_local_command_paths` は「トークンが `$HOME` を含む」か「拡張子が .py/.sh/.ps1」の時しか存在検査しない。拡張子の無い外部スクリプトを絶対パスへ解決して焼くと、消えても誰も報告しないhookになる。`harness/config/hooks.toml` の `external_script` が `$HOME` 形のまま焼くのはそのため。
- `harnessctl.py:130` の `candidate.name == "_python"` は退役したanywhere-agentsシムのためだけの1行。消しても `test_probe_reports_missing_claude_hook_dependency` はfixtureの両トークンが `$HOME` を含むので通る。検出器の方針判断ゆえ確信ゲートでsurfaceに留めてある。

## plan 台帳(Ivy)

- `_dev/plan/` に決着印の規律が無い。plan は durable な役なので消さず、冒頭かphase 見出しに現況(完了/棄却/実行不能)を書く。判定は必ずオラクルで裏を取る ── 実装の有無を grep し、decisions が退役を確認しているかを見る。
- 決着印が無いまま残っている plan(オラクル未取得): bottom-terminal-panel / files-tree-vscode / tauri-migration。
- plan → TODO の切り出しが落ちると、決まっている物が実行されないまま凍る。conversation-1screen Phase 0(起床層の退役)が数時間そうなっていた。plan に書いてあるのに TODO に無い phase は doc-sync で拾う。

## 自分が書いた指示 doc(最大の盲点)

- 退役や撤去を記録した直後の session は、その頭のまま SKILL.md / CLAUDE.md / reference へ履歴を書く。`(gen=N)` の版スタンプ、「かつて…」「時代の…」「N に退役した」が出る。指示 doc は前向きの命令で、理由は decisions と architecture が持つ。
- 走行のたびに自分の当日編集へ detector を当てる: `grep -n 'gen=[0-9]\|20[0-9][0-9]-[0-9][0-9]\|かつて\|時代\|退役' <触った SKILL.md と reference/*.md>`。
- em-dash も自分が新規に書いた題で出る。既存の H1 に在る em-dash は書き換えず surface へ。
- em-dash は題だけでなくコード内の「人が読むメッセージ」にも出る ── test の失敗出力、console.error のテンプレート文字列、banner。2026-07-15 は自分が当日書いた `console.error(\`FAIL: ${name} — want ...\`)` が hit した。detector は md だけでなく当日触った .ts/.mjs にも当てる。
- 是正の線引きは「その行を自分が足したか」。`git show <自分のsha> -- <file> | grep '^+' | grep '—'` で判る。同じファイルに既存の em-dash が並んでいても、自分の追加行でなければ surface に留める。
- detector の pattern 自身と、違反例として引用する em-dash は対象外 ── 禁じているのは散文の句読点としての使用で、検出対象として引く分は literal が要る(leak gate の `leak-ok` と同じ扱い)。この MEMORY の直上2行がその実例で、走行のたびに自分の detector が拾うが是正しない。

## 出典索引(第7の役)

- harnessの四役に `sources` が足された。置き場は `_dev/sources.md`(gitignore・Google Driveで全PCへ配る前提)。書くのは「何を・どこから」と「借りたか/見送ったか」の2つだけで、改変内容は書かない ── 次の編集で腐って索引が嘘をつき始めるから。git がdiffを持つ。
- 外から来た物を見たら索引を引く。逆に、索引に無い外来物を見つけたら足す。2026-07-15 に superpowers(yolo の祖先)が索引に無かった。

## 出自を仮定しない

- `~/.claude` 直下に居るファイルはownerの物とは限らない。gitignoreがroot直下を全部落とすのでgit履歴が無く、出自を問う手がかりが面に無い。2026-07-15、`statusline.py` と `agent-quota.py` をownerの物と仮定してADRを書き `harness/quota/` へ畳んだ。実体は `yzhao062/anywhere-agents` のApache-2.0コードで、当日15:19の事故bootstrapが置いた物。upstream 134行中128行が逐語のままだった。
- 「二重化している」「参照が宙吊り」「docstringが実態と違う」を自分のrepoの欠陥と読む前に、外から来た物が外の文脈を連れてきた形を疑う。上の件では57行の逐語重複はupstream自身の重複で、宙吊りのplan参照も未配線のコマンド名もupstreamがupstream自身を指していただけ。「直しておいた」と書く前に、それが誰の欠陥かを一度問う。
- 出自のオラクル: 競合調査のクローンが `/private/tmp/agent-harness-research-20260715/`。当日入った物はここに原型がある。
- refactor前のファイルのオラクル: `~/.local/state/agent-harness/transactions/*/backups/`。surface symlinkで置換した後でも、installが退避した原型が取れる。
- 出自の誤りはdecisionsへ追記で訂正する(append-only)。帰属を付けるかはowner枠 ── 公開意図で形式か法的義務かが変わるので、事実だけ直して規約は問い木へ残す。

## Ivy の残骸の形

- 撤去した機構は、コメントより先に「人に見える面」に残る。空中央のヒント(CENTER_EMPTY)・バナー文言・view に焼き込まれた文字列。残骸は黙って腐るのでなく、人へ退役済みの操作を教える。
- 焼き込み済み view は `python3 scripts/rebake.py <view>` で刺し層を焼き直さないと古い文言が残る。narrative/ は凍結なので触らない。
- worker(subagent)が書く bugs/*.md には `**` 強調が混じりがち ── worker prompt の体裁指定か doc-sync の detector 剥がしで受ける(2026-07-16 に5ファイルで実発)。
- ivy の「遅くなる」系症状はまず「積み上がる系」(dispose 漏れ・fallback の失敗キャッシュ・粘着タブ)を疑う ── 2026-07-16 に同型3連(external 粘着 / monaco-loader 失敗キャッシュ / closeTab の editor 未 dispose)。傷の言語化は「生成と破棄を対で見る」「fallback を書いたら戻り道を同じ commit で設計する」。
