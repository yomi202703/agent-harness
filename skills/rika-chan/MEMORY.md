# rika-chan memory

main が走行前に読み、走行後にrepo固有の発見を書き足す。

## runtime と canonical

- `agent-harness` はClaude/Codex harnessのcanonical source。runtime skill directoriesはcanonical packageへのsymlinkで、編集元にしない。
- skillの `_dev/` はgitignoredなprotected on-disk state。STATUS/TODO/decisions/architecture/grill/planを掃除してもgit statusには出ない。bugs/とnarrative/はtracked。
- `~/.claude` は固定runtimeなのでworktreeを使わず、共有tree上の並走sessionと協調する。
- 並走sessionがindexや同じfileを触っている時は、そのsessionのcommitを待つか、自分のhunkだけをstageする。相手のWIPをclosing commitへ混ぜない。
- `harness/global/CLAUDE.md` を編集したら Codex 側 global `harness/generated/AGENTS.md` が stale になる(tracked 生成物・`render_harness.py` が global を逐語埋め込み)。編集後に `python3 scripts/harnessctl.py audit` は symlink を ok-link と見るだけで stale を見ないので、必ず `render_harness.py` を回して AGENTS.md を追従させる。2026-07-18、global の progressive-disclosure diet でこれを踏んだ(ripple-check が拾った)。
- global から reference doc を指す時は「next to this file」でなく repo 相対 `harness/global/reference/<file>` で書く。Claude(~/.claude/CLAUDE.md → harness/global/)と Codex(~/.codex/AGENTS.md → harness/generated/)は symlink 元が違い、「隣」は surface ごとに別の場所を指すため。両 surface は同じ1ファイルから render するので repo 相対なら一意に解ける。

## governance

- `packages/personal-ops-skill` は自前の四役を持つ(`docs/STATUS.md`・`docs/TODO.md`・`docs/decisions/` ── 日付トピックファイル)。self-harness/stream/self-model/pattern-coach を触った doc-sync はこの package 台帳に書く。harness 直下の `docs/decisions/` ではない。2026-07-18、self-harness の prediction-stamp 採用をここへ記録し STATUS の test 数(133→146)を現況化した。
- skill-shape の自著リスク実例(2026-07-18): 自分が書いた reference doc(evaluation-contract.md)に arXiv provenance を入れていた。runtime 読込 doc は前向き声・WHY≤1節なので出典は maintenance 側(vault/decisions)に置き doc からは外す。変更行を記憶でなく読み直して捕まえる Ship gate が効いた。
- 同型の再発(2026-07-18・superdeepresearch): 自分が書いた SKILL.md「Executors」に事故の実測値(~566k tokens・ASR session 名)を、reference/idea-audit.md に「query-generation cycle 2 で3件」の逸話を埋めていた。どちらも decisions に既に書いた事実で runtime doc には不要 ── 前向きな WHY 1節に畳んで数値・日付・vault名を削った。自著 doc の provenance は「証拠として貼りたい」動機で毎回入り込むので、`grep -nE '2026-|<数値>|Measured on real data'` で自分の変更 doc を機械照合すると速い。
- superdeepresearch の reference/*.md は wrap 混在: board.md / night-run.md / idea-audit.md は hard-wrap(~72桁)、SKILL.md / loop-controller.md は1段落1行。skill-shape 標準は後者(hard-wrap 禁止)だが board.md が先行 hard-wrap で通っているため新 reference をそれに合わせた。厳密には標準違反で、揃えるには全 reference を1行化する別走行が要る(今回は churn 回避で surface のみ)。

- Ivyの四役は独立repoの `~/Projects/ivy/_dev/` 配下(gitignore・on-disk運用 ── STATUS/TODO/architectureを掃除してもgit statusに出ない)。bugs/とnarrative/はtracked。問い木は `_dev/grill/`、settled planは `_dev/plan/`、決着した木は `_dev/archive/grill/`。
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

## design / house style

- 視覚 house style の一次ソースは `harness/global/reference/visual-design.md`(2026-07-18 新設・散文のみ・skill でなく reference doc)。artifact-design が譲る先。ivy 固有 enactment(4層機構・token バインド・rebake 縛りの禁則)の enforced 真実は app repo の `~/Projects/ivy/templates/view-rules.json`。ivy skill(design.md・playbook.py・reference 4枚含む)は 2026-07-19 退役済み ── design blurb 追従や skill reference の em-dash 様式の手当ては、対象doc が消えたため不要になった。

## permission classifier

- auto modeのclassifierは `git push origin --delete <branch>`(remote branch削除)と `skillctl.py validate --all` を止めることがある。前者はsurfaceへ落とす(merged確認のshaを添える)。後者はownerに実行を頼む一行を返りに載せる ── 再試行やbash迂回で押さない。

## Ivy touchpoints

- Ivyは独立repo `~/Projects/ivy`(2026-07-17にagent-harness/skills/ivyから履歴ごと分離)。product code・器・四役は独立repoにある。かつて doctrine(方法論)を harness側 thin skill(`~/.claude/skills/ivy`)に残していたが、2026-07-19 に skill 退役 ── ivy は単体完結し、方法論も器・禁則registry(`~/Projects/ivy/templates/view-rules.json`)・`~/Projects/ivy/_dev/architecture.md` に内包(harness decisions 2026-07-19-ivy-skill-retirement)。過去docに残る `skills/ivy/…` 表記は史実で live path ではない。
- API契約は `~/Projects/ivy/templates/ivy-serve.py` 冒頭、clientは `~/Projects/ivy/templates/workbench.html`、不変条件と四役配置は `~/Projects/ivy/CLAUDE.md` を一次にする。
- Monacoは0.55.1にpin(2026-07-18・日本語IME折返し行複製の修理でEditContext方式の世代へ・旧は0.52.2)。loaderは `templates/monaco-loader.js` がworkerMain.jsの実在で新旧レイアウトを自動判定。実IMEはヘッドレスで再現できずCDP自動テスト無し ── bugs/2026-07-18_ime-composition-duplicates-wrapped-line.mdが対応表。IME系の報告はまず面(Monaco編集/検索窓/刺しカード)を切り分ける。
- xlsxは2モード(2026-07-18・owner「Excelの画面のように」): 既定=`/api/xlsx` のHTMLグリッド(列名/行番号sticky・変換ゼロで即表示)、切替pill=印刷レイアウト(LibreOffice矯正PDF→PNG)。旧「見た目最忠実PDFが既定」は速度で反転済み。
- テーマ既定=glass(dark ガラス・owner裁定2026-07-18)、light は ?theme=light / ◐ トグルでopt-in。2組トークンは `workbench.html` の `:root` と `html[data-theme=glass]`(view-style.cssではない ── 器の話でviewの禁則registryの対象外)。
- 端末は素のlogin shellだけを起こしclaudeはownerが打つ。完了glowはclientの `onBell`。server側の配線は持たない。
- 左サイドバーの検索はファイル名検索(scope=今のフォルダ)。全文grepへ戻すとscope既定HOMEで8s timeoutしゼロ件になる。
- ツリーと検索の「人の目で隠す」台帳は `<treeRoot>/.ivyignore`。UIは自分が書いた "/rel" 行だけを足し引きし、人が書いたパターンには触らない。
- file watcherは `/api/treeevents` と `watchTreeDir` のSSE 1本で最深directoryを追う。
- 実server依存のE2Eはgate外でChrome CDPを使う。server/templateを変えたら `:8090` と開いているbrowser tabをreloadする。
- 実ファイルを作るE2Eはツリー根を `window.IVY_ROOT`(CDPの addScriptToEvaluateOnNewDocument で navigate 前に注入・Chromeは about:blank で起こす)で使い捨てfixtureに固定し、触る前に根を照合して落ちる。素で開くと根はHOMEなので、固定しないE2Eは黙って人のHOMEに作る ── 実際に `~/.codex` へ作っていた。見本 = tests/e2e_tree.mjs。字面で捕まらないのでlintは無く、CLAUDE.mdの不変条件が唯一の入口。
- `.ivy/gate.sh`(app repo)は rebake_lint / rebake_date / residue_lint / search / title_home / favorites / wikilink / stream_view / attention_view / selfmodel / sqlite の11本(実サーバ非依存)。repro_gate / mutate_gate は退役した ivy skill 側にのみ在り app の gate.sh には元から入っていない(2026-07-19 skill 退役で消失・この行の旧「4本」記述は退役前から誤りだった)。residue_lintはテストが残骸を残す字面(finallyを持つtry内のprocess.exit / HOME直下のmkdtemp)を落とす。使い捨てrootは `tmpdir()` 既定、under_homeを通す必要がある時だけ `~/.cache` へ。
- 刺し送信は自originのbase、刺しcard生成は `__ivyOpenStrikeCard` を辿る。

## maintenance gates

- runtime hook surfaceのdriftは `python3 scripts/harnessctl.py install --replace` でcanonicalから再設置し、`audit` と `doctor` の順で確認する。
- installがskill collisionで止まった時の典型は「runtimeが古いrender(絶対パス表記)+ `__pycache__` を持ち、canonicalはチルダ可搬形」。diffを読んで無害を確認してから `--replace`(transaction backupが残る)。2026-07-17にself-harnessで実発。
- このrepoは独立skill群の集合でrootのPython/Node manifestを持たない。deadcode検出器は候補抽出に使い、HTTP handler、parser callback、unittest lifecycleはframework到達点として保持する。
- registryからskillを外した時は、`~/.local/state/agent-harness/managed/surfaces.json` のmanaged-set ledgerが前回fingerprintと一致するsymlinkだけを次回installで退役させる。skills・typed agents・Claude MCPは同じ所有権規則で掃除され、手作業の削除は不要。`--retire-legacy` は旧 `~/.codex/skills` treeの移行だけを担う。statusを持たないversion-0 group manifestは旧installerが完了後に書いた形式なので、interrupted recoveryではcommittedとして扱う。
- 退役skillの残参照を探す時は `rg --hidden` を使う。通常の`rg`はtrackedな`.ivy/`も無視するため、2026-07-19のivy skill退役後に`skills/teardown/.ivy/serve.sh`の旧runtime参照を一度見落とした。viewは保持し、独立ivy appの`$HOME/Projects/ivy/templates/ivy-serve.py`へredirectした。
- `orchestrate` は breadth(名指し・並列が効く独立task)専用のdelegate loop。`yolo` は独立した薄い許可skill(2026-07-17 再分割・superpowers版の再輸入ではない)で、承認済みゴールをmain自身が確認なしで完走する。`.ivy/*.archive.md` に出る「完全yolo」「夜間yolo」はownerが語として使った跡で、撤去の残骸ではない。到達性で語のhitを残骸と読まない。
- skillの新設/復活の前に `docs/decisions/` を名前でgrepする。yoloは07-15に退役台帳があり、07-17の再分割はその反転だった ── 反転は新fileでなく同じtopic fileへappendし、TODOの発火済みDeferred(実測待ち)を同時に畳む。
- probeの `missing_local_command_paths` は「トークンが `$HOME` を含む」か「拡張子が .py/.sh/.ps1」の時しか存在検査しない。拡張子の無い外部スクリプトを絶対パスへ解決して焼くと、消えても誰も報告しないhookになる。`harness/config/hooks.toml` の `external_script` が `$HOME` 形のまま焼くのはそのため。
- `harnessctl.py:130` の `candidate.name == "_python"` は退役したanywhere-agentsシムのためだけの1行。消しても `test_probe_reports_missing_claude_hook_dependency` はfixtureの両トークンが `$HOME` を含むので通る。検出器の方針判断ゆえ確信ゲートでsurfaceに留めてある。

## tabby プラグイン(agent-harness, 2026-07-17 統合)

- owner 自作の2プラグイン(グロー本体 = `packages/tabby-claude-status/`、`tabby-ime-fix/`)を vendored。`packages/tabby-claude-status/` 配下の docs/CLAUDE.md/bugs はそのプラグイン repo の凍結インポート物 ── 出自を仮定しない が効く所で、内部参照(3つの兄弟プラグイン言及・旧パス)を agent-harness の欠陥と読んで整形しない。ADR と `_dev/sources.md` が出自を持つ。
- 注意フック本体は harness 所有: `harnessctl.py entries()` の SurfaceEntry が `packages/tabby-claude-status/hooks/tabby-claude-hook` を `$HOME/.local/bin/tabby-claude-hook` へ配置。hooks.toml の external_script 登録は不変(settings.json パス不変)。無条件 entry なので Tabby 無しマシンへ scope するなら entries() と hooks.toml の2箇所を戻す(TODO P2)。
- live Tabby は `~/Library/Application Support/tabby/plugins/{package.json,node_modules/*}` で agent-harness 側 build を symlink。他人 clone の `tabby-scroll-fix` は `~/Projects/tabby-scroll-fix` へ独立(origin a-rank より1コミット先行のローカル修正あり・clone し直しで失う)。旧 `~/Projects/tabby-claude-status` は live 依存ゼロの凍結アーカイブ(削除は owner 枠・履歴は private remote にも在り)。
- ビルドは harness 外(node-free 方針)。`tabby-ime-fix` は upstream peer 衝突で `.npmrc`(legacy-peer-deps=true)同梱。手順一次記述は README「Tabby plugins」節。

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

## lab_akatsuki_pipeline(2026-07-17 初走行)

- 四役はモジュール別 `<module>/成果物/`(pipeline_13・aegis・factcheck)。pipeline_13 の decisions はトピック別分割(`成果物/decisions/{横断,主体性心情,規制遵守,認知,乗換,報告,callfacts銘柄}.md`)。5番目の narrative はルート `narrative/`。ルートに集約しない。`_dev/`(plan/grill)は 2026-07-17 に新設した。
- pipeline_13 は「凍結(検証参照アーム)」が STATUS の現況。コード欠陥を見つけても即修正でなく申し送りに倒す。
- `.ivy` の view 本体はコミットする例外。PII 入り view は個別 gitignore する慣習があり(`.gitignore` の「口座番号入りの view は非追跡」節)、2026-07-17 に `.ivy/*.local.html` の pattern を追加=実物の通話全文を埋めるローカル view は名前で自動非追跡。個別列挙より pattern が安全。
- leak_scan --tracked の DATAFILE warn は `deploy/db/tables.csv`(7行のテーブル名一覧・口座番号0件)。顧客データでないので通す。
- view を消す前に `git grep <view名>` を必ず当てる。2026-07-17 に旧 view 16枚を owner 裁定で撤去したら、生きた TODO/foundation が成果物として指していた(pipeline_13 TODO の Active 2件・aegis TODO の Deferred 1件=owner が裁定に使う review view・aegis tasks の STATUS/foundation・aegis/wiki の REPORT)。decisions 側の参照は append-only の歴史なので触らないが、TODO/STATUS/foundation は生きた依存。`.ivy` は view だけ見ると孤立して見えるが、台帳から名指しで参照される。
- この repo の TODO/STATUS は `**` 強調と em-dash を多用する(owner 側の既存文)。自分が足した行でなければ surface に留める ── 是正すると owner の台帳を大書き換えすることになる。
- 刺し/IDE/watcher は 2026-07-17 に廃止進行中。repo CLAUDE.md の「窓 :8078」「刺しは pull 一本」「session_boot.sh が strikes を報告」の記述は現況と食い違うが、移行の着地が未確定なので rewrite でなく surface。`.ivy/serve.sh` は移設された `ivy-serve.py`(→ `~/Projects/ivy/templates/`)を指したまま壊れている。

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

## Ivy 独立(2026-07-17・上の「Ivy touchpoints」を上書きする現況)

- ivyはstandalone repo `~/Projects/ivy`(subtree split・履歴つき)。agent-harnessの `skills/ivy` はthin skill(SKILL.md + reference/ + playbook + repro/mutate gate + executor prompts の18 file)で、appコードは無い。`~/.claude/skills/ivy` symlinkは不変のままthin skillを指す。
- 四役は `~/Projects/ivy/_dev/`(gitignored)+ tracked bugs/・narrative/。API契約は `~/Projects/ivy/templates/ivy-serve.py` 冒頭。不変条件は同repoのCLAUDE.md。
- 端末・完了glowは退役済み(2026-07-17)── 上の「端末は素のlogin shell…onBell」行は歴史。serverはserve+save+scanのみ。
- stale pageはboot-id auto-healが自己修復する(clean=自動reload / dirty=バナー)── 「server立て直し後にreloadを頼む」運用は不要になった。
- ~/Projects/ivy は今回leak hooks(pre-commit/pre-push)を導入済み。leak_scan --trackedはclean。

## Ivy recent-and-favorites(2026-07-18・題/最近/お気に入り)

- 口が2つ増えた: `GET /api/recent?dir=&root=&limit=`(左バー「最近」= 今開いているフォルダ配下の md/html を mtime 降順・題つき)、`GET|POST /api/favorites?root=`(左バー「お気に入り」= HOME 範囲・台帳 `<root>/.ivyfavorites`)。API 契約は例によって `templates/ivy-serve.py` 冒頭。
- 台帳 `.ivyfavorites` は `.ivyignore` と全く同じ作法 ── ツリー根のドットファイル・1行1絶対パス・UI は自分が書いた行だけ足し引きし人の手書き行/注釈に触らない・実在しないパスは返す時だけ落とし台帳からは消さない。次に触る session はこの対称性を壊さない。
- HOME 境界の scar(bugs/2026-07-17_file-title-symlink-escapes-home.md): `_file_title` が scandir(follow_symlinks=False)由来の path を realpath せず open すると、HOME 外へ出る symlink の中身が題として漏れる。`/api/file` は 404 で拒むのに検索と「最近」が漏らしていた。今は `_file_title` 内で realpath+under_home 関門。台帳(owner が手で任意 path を書ける面)を読む口は必ずこの関門を通す。再発ガード = tests/title_home_boundary.py / tests/favorites_boundary.py(どちらも実サーバ非依存・.ivy/gate.sh に載る・module の HOME_REAL を patch する dynamic-import 型で pyright が Optional/attr を鳴らすが accepted idiom)。
- `_titleable(name)` = md/html/.htm かつ not .seen.html。検索(1088)と favorites(1162)が使う。`_walk_recent:552` は同じ述語をインラインで持つ(both live・DRY 余地だが refactor 案件で残骸ではない)。`.seen.html`(前回見た版の内部状態)は題を出さない ── 人の面に出さない禁止線。
- habitation-pending(verdict ~07-25・killable)。だから CLAUDE.md 不変条件と architecture.md にはまだ焼き込んでいない ── 殺されたら不変条件が残骸になる。STATUS/decisions/plan の3枚が現況を既に持つ。keep 裁定が出てから CLAUDE.md(`.ivyfavorites` を `.ivyignore` の隣に)と architecture.md へ畳む。
- orchestrate 観察: 全 phase 逐次・単独 writer + 各 phase fresh review で、review が実効2件(node_modules 反転・HOME 脱出)を出荷前に仕留めた。時間の支配項は review でなく worker のコールド起動の往復。combined 最終 review(F)は各 phase 独立・全 review 済みなら費用対効果が薄く owner 裁定で落とせる。

## Ivy wikilink 臓器(2026-07-18・Obsidian vault を md preview で読める化)

- owner の Obsidian(vault 4枚: ~/ai-wiki / aegis/wiki / graft / superdeepresearch)は全 vault で community plugin ゼロ・core 既定のみ。実需要は「[[wikilink]] で繋がった md を辿って読む」の一点。だから移植したのは「解決して開く」だけで、新規作成/backlinks/graph は持たない(次の臓器候補)。
- 口が1つ増えた: `POST /api/wikilink {src, targets:[]}`。vault 根 = `.obsidian`/`.git` を持つ最近傍祖先(無ければ src の dir・HOME 打ち止め)。索引は `/api/search` の `_search_index` に相乗り(専用索引もキャッシュも持たない)。API 契約は例によって `templates/ivy-serve.py` 冒頭。
- 実データが順位規則を1つ決めた: ~/ai-wiki の `.narrative-gaps/`(ドット dir の影コピー)が辞書順で `narratives/` 本体に勝った。Obsidian はドット dir を vault 外扱い ── 順位は「ドット dir 外 > 浅い方 > 辞書順」、影しか無ければ影(過剰拒否しない)。次に順位を触る session はこの scar を踏まない。
- 関門は title と同じ: 索引は symlink を辿らず歩くので HOME 外を指す symlink が「ファイル」で入る。解決先も realpath+under_home を通す(bugs/2026-07-17_file-title-symlink-escapes-home.md と同じ穴)。
- client: `mdInline` が `[[target#見出し|別名]]` を `<a class=wikilink data-wl>` に(解決はしない)。描画後 `wikilinkPass` が状態の無いアンカーだけ1回の POST でまとめ引き(差分パッチで据え置いたブロックは再照会しない)。クリックは解決済みだけ openFile、`#見出し` は `revealHead` が preview の見出しへ着地(タブ実装着前に走った時は見えてから再試行)。
- 再発ガード = tests/wikilink_repro.py(gate 入り・実サーバ非依存)+ tests/e2e_wikilink.mjs(実 Chrome・gate 外・手流し)。gate は今 10-stage(...favorites_boundary/**wikilink**/stream_view...)。
- worktree-first で作った(branch worktree-wikilink・habitation 中の :8090 に触れず)→ owner「mergeして」で 07eeb52 に --no-ff 合流。merge-base 0e9c37f 以降 main が glass/IME/xlsx で両ファイルを触っていたが ort auto-merge が字面衝突ゼロ(wikilink は別リージョン)。habitation-pending(verdict ~07-25・killable)。

## CLAUDE.md への畳み込みは pending でも起きる(MEMORY 134 の訂正)

- MEMORY 134 は「recent-and-favorites は habitation-pending だから CLAUDE.md にまだ焼き込んでいない」と書くが、commit a388d82「recent-and-favorites の不変条件を畳む」が pending のまま CLAUDE.md へ full fold 済み(「最近」「お気に入り」不変条件節・.ivyfavorites・gate 列挙の title_home_boundary/favorites_boundary が現に載る)。実際の owner 慣習は「shipped+dogfooding に入ったら verdict を待たず CLAUDE.md へ畳む」。134 の記述は現況遅れ。
- ゆえに wikilink も本来なら畳める側だが、07-18 のこの走行では merge 直後(habitation signal ゼロ・verdict ~07-25)なので、STATUS の stage count(9→10・current-snapshot の役なので即直す)だけ直し、CLAUDE.md の gate 列挙 + endpoint 不変条件は verdict までまとめて保留・surface した。keep 裁定が出たら wikilink を1単位で畳む(endpoint / .ivyignore との関門作法 / gate 列挙 wikilink_repro を CLAUDE.md 器の不変条件へ)。

## e2e バナーの em-dash は repo 全体の統一慣習(detector 偽陽性)

- tests/e2e_*.mjs 8枚が一様に `console.log('E2E XXX OK — ...')`(U+2014 em-dash)を使う。em-dash detector(MEMORY 86)は自分が当日足した e2e_wikilink.mjs の3行を拾うが、これは8枚統一の house 慣習で、1枚だけ `──`/`-` に直すと統一が崩れる=是正でなく regression。global CLAUDE.md の em-dash 禁止は scope が「chat/commit/PR」で test console バナーは対象外。confidence ゲートで surface に留める(直すなら8枚一斉=別案件・この session の touch 外)。

## veins(2026-07-17 二度目の走行)

- 四役は `skills/veins/_dev/`(gitignore)。decisions は 2026-07-17 の Language policy 境界をまたいでいる ── 117行目までが日本語(policy 前・forward-only で不可侵)、それ以降が英語。次に足す時は英語で、既存の日本語を英訳し直さない。
- judge が読む doc は SKILL.md と `_dev/audition-rubric.md` の2枚。rubric は runtime に読まれる reference なので skill-shape の規律が同じく効く ── caps 強調(NOT/TRANSFERABLE MECHANISM)がここに湧く。
- SKILL.md は audition の指示元なので、ここに書いた事前確率が judge の prompt へ漏れる。「候補の大半は明白な棄却」「分類は大抵明白」がその実例で、rubric から削っても SKILL.md 側に残っていた。judge への doc を直す時は2枚を対で見る。
- SKILL.md:36 の「REVIEW the passes」「SELECT which」は既存行の caps 強調。自分が足した行ではないので surface に留めてある。
- `_dev/plan/gate-width.md` は段階1-3/6 完了・4-5 未走で、冒頭に決着印つき。オラクルは db(`pragma_table_info` で observed_format の有無 / `re_observed is not null` の件数=再審査の痕跡)と rubric の gate 見出し。
- db.py:100 の `if not existing: return []` は init_db 経由では到達不能だが、直接呼び出しの guard として review が妥当と判定済み。確信ゲートで保持 ── 到達性で毎回引っかかるので再検討しない。
- `migrate_to_db.py:262` は `db.DB_PATH` をラベルに print するが接続は `db.connect()` 経由。`connect(db_path=DB_PATH)` の既定は import 時に束縛されるので、`db.DB_PATH` を差し替えても接続先は変わらずラベルだけ動く。本番では一致するのでテスト時だけの罠。veins.py:487 も同型。

## worker の暴走(2026-07-17)

- 依頼していない commit を打つ worker がいる。共有ツリーで統合判断は main の役なので、implementer prompt には「変更は working tree に置いて返す・commit しない」を明示する。事後に気づいても、他セッションの commit が上に積まれていたら revert しない。
- `t1_test.py` のような検証スクリプトを repo 直下に作る worker もいる。scratchpad を渡していても起きるので、prompt で置き場を名指しする。

- superdeepresearch の vault に `dictionary.md` が加わった(2026-07-19)= 定義層(grounded floor-closed な term 定義・verdict なし)。gaps.py/lint.py は STATUS/decisions 同様これを wiki-node scan から除外する governance/definition doc として扱う ── wiki node ではなく、掃除対象の content でもない。同 session で promotion-gate を fanout 非依存化(grounding_claim_violation / refute_by provenance)。skill の runtime doc に provenance を埋める癖はこの回は出さず済んだ(自著追加行を `git show <commit> | grep '^+' | grep -E '2026-|<数値>|vault名'` で照合、clean)。
