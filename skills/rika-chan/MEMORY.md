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

- `packages/personal-ops-skill` は自前の四役を持つ(`docs/STATUS.md`・`docs/TODO.md`・`docs/decisions/` ── 日付トピックファイル)。self-harness/stream/self-model を触った doc-sync はこの package 台帳に書く。harness 直下の `docs/decisions/` ではない。2026-07-18、self-harness の prediction-stamp 採用をここへ記録し STATUS の test 数(133→146)を現況化した。2026-07-20、pattern-coach を廃止し stream の investigation 経路へ畳んだ(四役→三役)。判定基準は「自前の canonical state を持たない役は skill ではない」。
- skill-shape の自著リスク実例(2026-07-18): 自分が書いた reference doc(evaluation-contract.md)に arXiv provenance を入れていた。runtime 読込 doc は前向き声・WHY≤1節なので出典は maintenance 側(vault/decisions)に置き doc からは外す。変更行を記憶でなく読み直して捕まえる Ship gate が効いた。
- 同型の再発(2026-07-18・superdeepresearch): 自分が書いた SKILL.md「Executors」に事故の実測値(~566k tokens・ASR session 名)を、reference/idea-audit.md に「query-generation cycle 2 で3件」の逸話を埋めていた。どちらも decisions に既に書いた事実で runtime doc には不要 ── 前向きな WHY 1節に畳んで数値・日付・vault名を削った。自著 doc の provenance は「証拠として貼りたい」動機で毎回入り込むので、`grep -nE '2026-|<数値>|Measured on real data'` で自分の変更 doc を機械照合すると速い。
- superdeepresearch の runtime surface が SKILL.md + reference 1本 + triage.py に畳まれた(2026-07-20)。無人ループ(frontier/gate/cycle/night-run)と台帳層(逐語引用・source frontmatter・反証段・quotes/grounding/current_numbers)を `_dev/archive/loop/` と `_dev/archive/ledger/` へ退避。reference は11本→1本。`_dev/` は gitignore なので `git mv` で追跡下へ入れず、tracked 側は削除・実体はディスク残置が正しい形(この session で2回踏んだ)。
- doc-sync も skill-shape も捕まえられない欠陥がある(2026-07-20・superdeepresearch): 形式は正しく事実も正しいのに owner の問いに寄与しない文章。実走行の台帳85行のうち28%がこれで、原因は skill が sub-question を自分で2本発明したこと。検出器は bold/em-dash/hard-wrap/provenance という「形」しか見ないので関連性の欠陥は構造的に不可視。走行後に owner へ「何割が寄与したか」を訊く以外に測る手が今は無い。
- 自著 provenance の五度目を commit 前に止めた(2026-07-20)。効いた手順: 書いた直後に `detect.sh` + 行長 awk + `grep -noE '\b[A-Z]{3,}\b'` を回し、その上で1行ずつ「実行体の動作が変わるか」で判定する。変わらない数値は decisions へ。四度目(全面書き直し直後)も五度目(規則追記時)も、自分が書いた直後が最も入りやすい局面だった。
- 三たびの再発(2026-07-20・superdeepresearch): SKILL.md の P2 に足した新段落が 4,917 字で file 最長になり、深さ表・arXiv id・`Measured 2026-07` を丸ごと抱えていた。同じ根拠は `_dev/decisions.md` に逐語で入っているので runtime 側は規則だけに畳んで 2,692 字にした。判定は主観でなく比率で出る ── `grep -n '^- P' SKILL.md | awk` 相当で箇条の長さを並べ、他の P 段(P0 888 / P1 1883 / P3 563 / P5 459)から突出していれば証拠の貼り込みを疑う。自著段落は書いた直後ほど「全部要る」と見えるので、長さの比率という外形で殴るのが速い。
- superdeepresearch の wrap 混在は解消済み(2026-07-20)。hard-wrap 側だった board/night-run/idea-audit/loop-controller は無人ループ退役で `_dev/archive/loop/` へ落ち、残った SKILL.md と reference/vault-schema.md を1段落1行に揃えた。runtime doc は現在この2枚だけ。
- 四たびの再発(2026-07-20・superdeepresearch): 無人ループ退役で SKILL.md を全面書き直した直後、自分の新しい本文に「a live run put four wrong claims in prose」と実測 token 数を provenance として貼っていた(vault-schema.md にも同文)。同時に hard-wrap 109行・caps emphasis 7語・TODO の日本語書き直しも入れた。教訓は再発の頻度そのもの ── 全面書き直しは違反が最も入る局面なので、書いた直後に必ず `detect.sh` + `awk` で行長分布 + `grep -noE '\b[A-Z]{3,}\b'` を回す。判定は「実行体の動作が変わるか」の一点で、変わらない数値は decisions へ。
- harness 自身の四役は `docs/`(STATUS/TODO/decisions/)、問い木は root 直下 `_dev/grill/`。これは ivy の `_dev/grill/` とは別物 ── 混同すると owner の未決を踏む。2026-07-15、`_dev/grill/anywhere-agents-absorption.md` が自分の ADR の事実誤認を名指ししていた。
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
- 37と38の間の中間状態が実在する(2026-07-20)。相手の `rika-chan/memory:` commit から数分空いていても、その後に別件の commit が数十秒前に並んでいることがある ── rika-chan の走行は完走、session は生存中。この時は 38 の狭い形で走れるが、C0 が危ない: 相手が未 commit WIP を順に commit している最中なので、`git add -A` 相当の C0 は相手のWIPを掴む。自分が触ったpathだけを `git add` して打つ。測るのは HEAD が session 開始時から動いたかで、`git log -8 --date=format:'%H:%M:%S'` と現在時刻を並べれば秒で出る。
- 四役docの言語は2026-07-17のLanguage policy(global CLAUDE.md)が契約: 台帳(STATUS/TODO/decisions/bugs/sources)の新規エントリは英語、人間向け(grill木/plan/ivy view/chat)は日本語。forward-onlyなので既存の日本語エントリは回帰ではなく現状 ── 一括英訳もしない。英語の新規台帳エントリを「英訳回帰」として日本語へ戻さないこと。
- 並走sessionが未commitで持つファイルに自分の変更をmergeしたい時、外科的 stash が効く: `git stash push <path>` でその1ファイルだけ退避(他のWIPは温存)→ `git merge <branch>`(FFなら pointer 移動のみ)→ `git stash pop` で相手のdiffをmerge結果の上に復元。両者のhunkがdisjointなら pop はclean(先に `git diff <path>` で重なりを確認する)。相手のWIPをcommitも消去もせず、未commitのまま保全してmergeが通る。2026-07-19、harvest B/C(gate.py の deposit/sense)を、並走が collect_signals/CONDITIONS を未commitで持つ gate.py へこの形でmergeした。全 add はNG(相手のWIPを巻き込む)── 触るファイルだけstashする。

## design / house style

- 視覚 house style の一次ソースは `harness/global/reference/visual-design.md`(2026-07-18 新設・散文のみ・skill でなく reference doc)。artifact-design が譲る先。
- 具体資産(canonical palette `tokens.css`・templates editorial/deck/explainer・contrast/svg check)は repo root の `design/` unit(2026-07-19 集約 ── ivy から出した・trigger 付き skill にはしない)。visual-design.md が散文、design/ が値。
- ivy 方法論 skill(design.md 含む)は 2026-07-19 退役、ivy の旧 rebake/view-rules enactment は未使用。design blurb 追従や skill reference の em-dash 手当ては対象 doc が消えたため不要。

## permission classifier

- auto modeのclassifierは `git push origin --delete <branch>`(remote branch削除)と `skillctl.py validate --all` を止めることがある。前者はsurfaceへ落とす(merged確認のshaを添える)。後者はownerに実行を頼む一行を返りに載せる ── 再試行やbash迂回で押さない。

## Ivy(別 repo・harness に app 内部を持たない)

- ivy は self-contained な別 repo `~/Projects/ivy`(2026-07-17 subtree split・履歴つき)。viewer + serve/save/scan。真実は ivy 自身の docs が一次を持つ: 不変条件と四役配置=`~/Projects/ivy/CLAUDE.md`、API 契約=`templates/ivy-serve.py` 冒頭、設計=`_dev/architecture.md`、禁則 registry=`templates/view-rules.json`。ivy を保守する時はそれらを読む ── app 内部(Monaco pin・xlsx モード・recent/favorites・wikilink・gate.sh 段・endpoint 契約・HOME 境界 scar 等)はこの harness memory に持ち込まない(2026-07-19 集約で旧 ivy 各節を撤去・ivy repo が真実を持つ)。
- ivy 方法論 skill(`skills/ivy` / `~/.claude/skills/ivy`)は 2026-07-19 退役(harness decisions 2026-07-19-ivy-skill-retirement)。過去 doc の `skills/ivy/…` 表記は史実で live path でない。
- ivy の焼き機構(rebake.py / view-style.css / view-editorial・deck.html / view-rules.json / stream・selfmodel・attention baker + gate 5段)は 2026-07-19 に退役済み(ivy commit e2bb697・grill+plan は agent-harness の ivy-design-decouple)。ivy は純 viewer(serve + 配信時 strike 注入)。視覚 design の canonical は agent-harness の `design/` unit + visual-design.md 一本。ivy の view-style と harness の design/tokens.css が二重だった乖離はこれで解消。残す viewer 資産= ivy-serve.py/workbench.html/strike-layer.js/monaco-loader.js。token_report.py(Claude コスト baker)は独立で存続。
- ivy の四役は `~/Projects/ivy/_dev/`(gitignore・on-disk)+ tracked bugs/・narrative/。

## maintenance gates

- 死んだ Workflow は journal から回収できる(2026-07-20)。session limit 等で killed になった run も、完了済み agent の返り値は `~/.claude/projects/<proj>/<session>/subagents/workflows/<runId>/journal.jsonl` に全部残る。ただし journal は agent を id でしか持たず `meta.json` に label が無いので、結果を入力へ戻すには `agent-<id>.jsonl` の最初の user prompt を読んで自分で対応づける ── prompt に slug 等の識別子を必ず入れておくと後で効く。`resumeFromRunId` は同一 session 限定なので、session をまたぐ回収は resume でなく「回収データをファイルへ固定 → agent にそのファイルを読ませる継続 script」を書く形になる。args に大きな JSON を積まずに済む。
- runtime hook surfaceのdriftは `python3 scripts/harnessctl.py install --replace` でcanonicalから再設置し、`audit` と `doctor` の順で確認する。
- installがskill collisionで止まった時の典型は「runtimeが古いrender(絶対パス表記)+ `__pycache__` を持ち、canonicalはチルダ可搬形」。diffを読んで無害を確認してから `--replace`(transaction backupが残る)。2026-07-17にself-harnessで実発。
- collision のもう一種は device-identity 不一致(`--replace` で直すな)。managed 状態が `--machine mac-main`(device=mac-main)で入っているのに素の `install` を叩くと `--device <hostname>`(ivymeenoMacBook-Air.local)で render され、`~/.codex/hooks.json` 等の telemetry command が device 値だけ食い違って collision する。正解は `--machine mac-main install` ── `--replace` は device identity を fork するので誤り。collision を見たら「rerun with --replace」に飛びつく前に、rendered と installed の diff が device 値だけかを見る。2026-07-19、harvest 追加 install で実発。
- skill 新設時、`description` frontmatter に山括弧(`<` / `>`)を入れると skill-creator validator が install を止める(`Description cannot contain angle brackets`)。プレースホルダを書くなら prose trigger(「harvest this repo」)に。body/reference の `<url>` 等は対象外(description だけ)。2026-07-19、harvest/harvest-gh の `<target>`/`<repo>` で実発。
- このrepoは独立skill群の集合でrootのPython/Node manifestを持たない。deadcode検出器は候補抽出に使い、HTTP handler、parser callback、unittest lifecycleはframework到達点として保持する。
- registryからskillを外した時は、`~/.local/state/agent-harness/managed/surfaces.json` のmanaged-set ledgerが前回fingerprintと一致するsymlinkだけを次回installで退役させる。skills・typed agents・Claude MCPは同じ所有権規則で掃除され、手作業の削除は不要。`--retire-legacy` は旧 `~/.codex/skills` treeの移行だけを担う。statusを持たないversion-0 group manifestは旧installerが完了後に書いた形式なので、interrupted recoveryではcommittedとして扱う。
- 退役skillの残参照を探す時は `rg --hidden` を使う。通常の`rg`はtrackedな`.ivy/`も無視するため、2026-07-19のivy skill退役後に`skills/teardown/.ivy/serve.sh`の旧runtime参照を一度見落とした。viewは保持し、独立ivy appの`$HOME/Projects/ivy/templates/ivy-serve.py`へredirectした。
- `orchestrate` は breadth(名指し・並列が効く独立task)専用のdelegate loop。`yolo` は独立した薄い許可skill(2026-07-17 再分割・superpowers版の再輸入ではない)で、承認済みゴールをmain自身が確認なしで完走する。`.ivy/*.archive.md` に出る「完全yolo」「夜間yolo」はownerが語として使った跡で、撤去の残骸ではない。到達性で語のhitを残骸と読まない。
- skillの新設/復活の前に `docs/decisions/` を名前でgrepする。yoloは07-15に退役台帳があり、07-17の再分割はその反転だった ── 反転は新fileでなく同じtopic fileへappendし、TODOの発火済みDeferred(実測待ち)を同時に畳む。
- probeの `missing_local_command_paths` は「トークンが `$HOME` を含む」か「拡張子が .py/.sh/.ps1」の時しか存在検査しない。拡張子の無い外部スクリプトを絶対パスへ解決して焼くと、消えても誰も報告しないhookになる。`harness/config/hooks.toml` の `external_script` が `$HOME` 形のまま焼くのはそのため。
- `harnessctl.py:130` の `candidate.name == "_python"` は退役したanywhere-agentsシムのためだけの1行。消しても `test_probe_reports_missing_claude_hook_dependency` はfixtureの両トークンが `$HOME` を含むので通る。検出器の方針判断ゆえ確信ゲートでsurfaceに留めてある。
- `harness/config/settings.toml` の render(`render_settings`・render_harness.py:33,308)は `permissions`/`theme`/`model`/`effortLevel`/`skillOverrides`/`enabledPlugins` を forbidden key として reject する ── Claude UI がruntimeで書き換える鍵なので、harnessが宣言すると毎installでUIと喧嘩しownerの選択を潰す(scar付き doctrine)。だから permission系の不変条件(deny 床など)をharness側に持たせようとすると壁に当たる。runtime の `~/.claude/settings.local.json`(harness非管理・ownerの鍵)に置くのが唯一の道。かつ Claude Code の `permissions.deny` は Read/Glob/Write ツールを塞ぐが raw `Bash(cat secret)` は塞がない(bashは Bash() 規則で照合)── harness に runtime command evaluator が無いため。2026-07-19、folke/zaly harvest の adopt A で踏んだ。

## tabby プラグイン(agent-harness, 2026-07-17 統合)

- owner 自作の2プラグイン(グロー本体 = `packages/tabby-claude-status/`、`tabby-ime-fix/`)を vendored。`packages/tabby-claude-status/` 配下の docs/CLAUDE.md/bugs はそのプラグイン repo の凍結インポート物 ── 出自を仮定しない が効く所で、内部参照(3つの兄弟プラグイン言及・旧パス)を agent-harness の欠陥と読んで整形しない。ADR と `_dev/sources.md` が出自を持つ。
- 注意フック本体は harness 所有: `harnessctl.py entries()` の SurfaceEntry が `packages/tabby-claude-status/hooks/tabby-claude-hook` を `$HOME/.local/bin/tabby-claude-hook` へ配置。hooks.toml の external_script 登録は不変(settings.json パス不変)。無条件 entry なので Tabby 無しマシンへ scope するなら entries() と hooks.toml の2箇所を戻す(TODO P2)。
- live Tabby は `~/Library/Application Support/tabby/plugins/{package.json,node_modules/*}` で agent-harness 側 build を symlink。他人 clone の `tabby-scroll-fix` は `~/Projects/tabby-scroll-fix` へ独立(origin a-rank より1コミット先行のローカル修正あり・clone し直しで失う)。旧 `~/Projects/tabby-claude-status` は live 依存ゼロの凍結アーカイブ(削除は owner 枠・履歴は private remote にも在り)。
- ビルドは harness 外(node-free 方針)。`tabby-ime-fix` は upstream peer 衝突で `.npmrc`(legacy-peer-deps=true)同梱。手順一次記述は README「Tabby plugins」節。

## 自分が書いた指示 doc(最大の盲点)

- 退役や撤去を記録した直後の session は、その頭のまま SKILL.md / CLAUDE.md / reference へ履歴を書く。`(gen=N)` の版スタンプ、「かつて…」「時代の…」「N に退役した」が出る。指示 doc は前向きの命令で、理由は decisions と architecture が持つ。
- 走行のたびに自分の当日編集へ detector を当てる: `grep -n 'gen=[0-9]\|20[0-9][0-9]-[0-9][0-9]\|かつて\|時代\|退役' <触った SKILL.md と reference/*.md>`。
- em-dash も自分が新規に書いた題で出る。既存の H1 に在る em-dash は書き換えず surface へ。
- em-dash は題だけでなくコード内の「人が読むメッセージ」にも出る ── test の失敗出力、console.error のテンプレート文字列、banner。2026-07-15 は自分が当日書いた `console.error(\`FAIL: ${name} — want ...\`)` が hit した。detector は md だけでなく当日触った .ts/.mjs にも当てる(test console banner の em-dash は house 慣習で一様なら surface に留め、自分の追加行だけ直す)。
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

## superdeepresearch

- superdeepresearch の vault に `dictionary.md` が加わった(2026-07-19)= 定義層(grounded floor-closed な term 定義・verdict なし)。gaps.py/lint.py は STATUS/decisions 同様これを wiki-node scan から除外する governance/definition doc として扱う ── wiki node ではなく、掃除対象の content でもない。同 session で promotion-gate を fanout 非依存化(grounding_claim_violation / refute_by provenance)。skill の runtime doc に provenance を埋める癖はこの回は出さず済んだ(自著追加行を `git show <commit> | grep '^+' | grep -E '2026-|<数値>|vault名'` で照合、clean)。
