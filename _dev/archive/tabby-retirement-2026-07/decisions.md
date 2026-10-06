# tabby-claude-status decisions

append-only。このプラグインの実装判断を残す。スキル側の設計判断(なぜ dispatch を作るか・ファイル契約との位置づけ)は `~/.claude/skills/task-handoff/_dev/decisions.md` が一次。ここはその実装側。

## 2026-06-28 — tabby-ime-fix: 二重入力の取りこぼし対策を transaction-scoped dedup へ作り直し(ユーザー報告 + ChatGPT 相談)
- 対象は別プラグイン `tabby-ime-fix`(日本語/CJK IME の二重入力 fix)。同プラグインに独自 decisions が無いためここに記録。設計の一次は `tabby-ime-fix/src/decorator.ts` と README。
- 報告(残存症状): 既存 fix を入れてもなお「たまに」二重入力が出る。ユーザーの手がかり = 比較的長め・変換なしでタイピングして確定したときに勝手に2重になる。毎回でなく再現条件は直感で掴めない。
- 旧実装の弱点(確定): dedup が「直前と完全同一ペイロードが `DEDUP_WINDOW_MS=40ms` 以内」かつ `ARM_AFTER_END_MS=80ms` の固定時間窓。xterm.js の二重送出のうち2発目は `setTimeout(0)` 由来で、長い確定文字列だと DOM/描画/プラグイン処理の裏に回って 40/80ms を超えて遅延 → 重複と見なされず素通り。負荷依存ゆえ「長文・たまに」に一致。
- ChatGPT 相談(chatgpt-web 経由)の要点: (1)タイミング窓が狭いという根本原因仮説は妥当。(2)当初案「`compositionend.data`(確定文字列)と一致したら捨てる」は危険 — xterm.js 自身が compositionend.data は Chromium で不確実(特に韓国語)としており textarea から読む実装。これを唯一の真実にすると、data が本物の送出より先にセットされた場合に唯一の本物を消し得る。(3)正しい設計は「first-send-wins, generation スコープ」。
- 採用した設計(decorator.ts 全面改修):
  - composition 単位の transaction dedup。`compositionstart` で `sentTexts: Map<payload,time>` と `candidateTexts: Set` をリセット(=世代スコープが主たる正しさの保証)。
  - 最初の送出は常に通す。同一 composition 内で「既送かつ候補」の完全同一ペイロードが再度来たら、それだけ捨てる。これで唯一の本物を消す事故を排除。
  - `compositionend.data` は候補の seed(ヒント)としてのみ使い、空/誤りに備えて IME 窓内の最初の text-commit 送出も候補に補完。
  - `looksLikeTextCommit()` で C0 制御・DEL・ESC前置の制御列(矢印 `\x1b[D`・Backspace `\x7f`・改行)を候補から除外 → 確定直後のキーリピートを絶対に食わない(旧実装の誤爆穴も同時に封鎖)。space/句読点/絵文字/全角は通す。
  - 定数: `ARM_AFTER_END_MS=200` / `DEDUP_COMMIT_MS=200` / `WATCHDOG_MS=250`(据置)。窓は安全ヒューズに格下げ、世代が主。ログで 180–220ms の重複が出れば 250 へ、それ以上は別のイベント順序バグを疑う方針。
  - `DEBUG` ログを拡充(data 先頭/長さ/hex/compositionend からの delta/前回送出からの delta/世代)。実測で窓値を確定するための計器。未実測(ユーザーの再現待ち)。
- ビルド/配布: `node`(/opt/homebrew/Cellar/node/25.9.0_3/bin)で webpack 成功。live への配布は手動コピー不要 — `~/Library/Application Support/tabby/plugins/node_modules/tabby-ime-fix` は本プロジェクトの `tabby-ime-fix` への symlink。反映には Tabby 再起動が必要。実機検証は未実施(本会話では未再現確認)。

## 2026-06-28 — ロード復旧後の発覚事項とフォローアップ設計(ボタン重複アイコン / 06-27機能の未検証 / claude 自己 dispatch 構想)
- 06-27 機能はこれまで一度も実機で走っていなかった: 同日の根本原因エントリ(author 欠落でプラグインが丸ごとロードされていなかった)の帰結として、6/27 に「適用」と記録した一連(dispatch 追加 / pane glow / タブ色廃止 / ⌘D 素シェル化)はロードされていなかった以上、実機では未実行だった。今回のロード復旧が事実上の初走行。decisions の「適用」=コード書き済み・ビルド済みだが動作未確認の状態であり、実機検証は別途必要(本会話では未実施)。
- ツールバーの＋が2つ並んで区別不能(UX バグ・未対応): New Claude workspace(weight 5)と Dispatch Claude task(weight 6)が両方 `PLUS_SVG` の同一アイコン(src/index.ts:111-120)。ロード復旧で初めて2つ並んで表示されて発覚。右(dispatch)を別アイコン(例 `fas fa-paper-plane`)にすれば一目で判別可。今回は変更せず記録のみ。
- claude 自己 dispatch 構想(deferred / トリガー: ユーザーが実装を決めたら): claude(CLI エージェント)自身が Tabby 上で新ペインを開き、TASK 同梱の新 claude セッションにタスクを委任したい、という要望。
  - 既にできている部分: 「新セッションにプロンプトを焼いてタスク着手させる」本体は既存 `dispatch()`(src/index.ts:127-141)が argv ベイクで実現済み。sendInput でなく argv 焼きなのでレース取りこぼしも無い。
  - 欠けている唯一の難所: ターミナル側 → プラグイン側のトリガー橋。claude はペイン内の子プロセスで、レンダラ側の Angular サービス(`ProfilesService` 等)を直接呼べない。今は起動経路が「人間がボタンを押す」しかない。
  - 推奨設計: file-watch inbox。プラグインが監視 dir(例 `~/.tabby-claude/dispatch/`)を `fs.watch` → claude がジョブ JSON(`{cwd, prompt|TASK, where}`)を Write/echo で書く → 検知して読んで消し、既存 dispatch 相当を呼んでペイン/タブを開く。task-handoff のファイル契約思想と一致。契約(パス/スキーマ)はプロジェクト CLAUDE.md に置けば claude が自分で使える。
  - 未決3点: (a) 開く場所 = 新タブ/アクティブタブ分割(簡単) vs 依頼元ペイン分割(OSC エスケープで“そのペイン”を特定・厳密だが脆い)。(b) 渡し方 = cwd+TASK.md 契約 vs インライン prompt(両対応が楽)。(c) 暴走ガード = `--permission-mode auto` の claude が auto claude を増やせる自己複製能力。深さ上限/同時数キャップを入れる。
  - 今回は実装せず設計のみ記録(再導出コストを避けるため)。

## 2026-06-28 — 追加ペインを上/下方向にも割れる別ホットキーを追加(案B / ユーザー判断)
- 動機: ⌘D(`claude-new-pane`)は右分割固定。上(または下)に素シェルペインを足したい、というユーザー要望。既存の右挙動は変えず別キーで上/下を出す案B。
- 変更: `addShellPane()` に方向引数 `dir: 'r'|'l'|'t'|'b' = 'r'` を追加し、末尾の `tab.addTab(newTab, focused, 'r')` を `dir` 参照に。デフォルト引数のため既存 `claude-new-pane` 経路は不変(`addShellPane('r')`)。
- 新ホットキー2本: `claude-new-pane-top`(→`addShellPane('t')`) / `claude-new-pane-bottom`(→`addShellPane('b')`)。3か所に登録 — `ClaudeHotkeyProvider.provide()`(表示名 `New shell pane (top)/(bottom)`)、`ClaudeConfigProvider.defaults.hotkeys`(各 `[]`)、`hotkey$` 購読の分岐。
- 地雷回避(過去 ADR 反映): (1)`defaults.hotkeys` に新IDを宣言しないと HotkeysService がバインドを認識しない→宣言済み。(2)`platformDefaults = {}` はセーフモード回避のため不変。(3)`dist/index.js` は live と同一 inode(ハードリンク)ゆえ webpack が live を直接更新→手動コピー不要・ビルド後に .bak を取らない。ビルド後 inode 一致(19094453)と live バンドル内の新ID存在を確認済み。
- 既定キー未割当(各 `[]`)。反映には Tabby 再起動 → Settings → Hotkeys で `New shell pane (top)`/`(bottom)` に任意キーを割当が必要。ここまでは未検証(再起動とキー割当はユーザー操作)。
- なぜチョード(⌘D+方向)でないか: 現状 `hotkey$` は単発IDのみ流れる作りで、プレフィックス方式の配管が無い。別単発キーが素直。

## 2026-06-28 — プラグインが丸ごとロードされない不整合の原因特定と修正(author 欠落 / 名前衝突)
- 症状: どの workspace を開いても recall 固定、ツールバーの＋ボタン消失、⌘-D 無反応、glow 無し。すべて「プラグインが一切ロードされていない」一点の帰結(recall 固定は recoverTabs が保存済み `split:custom:recall` を復元し続けるため)。
- 一次原因(確定): Tabby 1.0.234 のプラグイン discovery (`plugins.ts` の package-info 読み取り) が `let author = info.author; author = author.name || author` を実行する。本プラグインの package.json に `author` が無く `undefined.name` で例外 → catch で `Cannot load package info for tabby-claude-status` を出して候補から除外 → 以降の `Loading …` に進まずロードされない。兄弟(ime-fix/scroll-fix)は `author: "blog"` を持つため通り、`Loading …` まで到達していた。Tabby 本体がこのローダ実装へ更新された時点で author 欠落の本プラグインだけが弾かれ始めた=「不整合」の正体。
- 切り分けの実証: DevTools console を `claude` で絞り、`Cannot load package info for tabby-claude-status`(plugins.ts:186) と、兄弟の `Loading scroll-fix/ime-fix`(plugins.ts:242) を確認。app.asar の discovery 実装(`keywords.includes('tabby-plugin')` の直後 `author.name || author`、失敗時 `Cannot load package info`)を読んで原因行を確定。
- 修正1(適用): package.json に `"author": "ivymee"` を追加。package.json はビルド対象でなく Tabby が直接読むので再ビルド不要、Tabby 再起動で反映。
- 修正2(適用 / 将来の地雷除去): ローカル名 `tabby-claude-status` は同名の公開 npm プラグイン(別物・TTS 系)と衝突しており、plugin-manager 経由の更新で取り違えが起き得る。npm パッケージ名を `tabby-ivymee-claude-status` にユニーク化。プロジェクトのディレクトリ名(`~/Projects/tabby-claude-status`)は据え置き(兄弟プラグインや symlink がぶら下がるため)。install 整合: live symlink を `node_modules/tabby-ivymee-claude-status` に張り替え(旧 symlink 削除)、`plugins/package.json` と `node_modules/.package-lock.json` のキーも更新。hotkey id / profile id / config.yaml は package 名に依存しないため不変。
- 教訓: 自作 Tabby プラグインの package.json には最低限 `name` / `author` / `keywords:["tabby-plugin"]` / `main` を必ず置く(author 欠落はローダ更新で突然死を招く)。ローカル名は公開 npm と衝突しない一意名にする。
- 手続きの反省: 原因特定に CDP debug port でのアタッチを試みたが、Electron 単一インスタンス＋サンドボックスの kill 不可で Tabby を多重起動させ混乱させた。正解は最初から DevTools console を一度開いてもらい discovery ログを読むことだった。次回はプロセス操作でなく console ログ読みを first move にする。

## 2026-06-27 — 追加ペイン(⌘D)を素のシェル化(案B / ユーザー判断)
- 動機: 初回 workspace 作成(＋ボタン→グリッド)で全ペインに claude が一斉起動するのは良いが、2枚目以降を追加するたびに claude が立つのは邪魔。追加ペインは素の zsh で workspace の cwd だけ継ぐのが良い、というユーザー判断。
- 変更: `addClaudePane` → `addShellPane` に改名。`buildWorkspaceProfile`(claude 焼き込み)でなく新設 `buildPlainProfile`(cwd だけ継ぐ `/bin/zsh -i`、claude 無し)を使う。claude を使いたければペイン内で手動で打つ。
- 不変: `create()`/`buildGrid()`(初回グリッドの claude 一斉起動)と `dispatch()`(TASK.md 初期プロンプト付き claude)はそのまま。今回触るのは ⌘D / new-pane hotkey 経路のみ。
- ステータス対象外化(案B): 「claude を起動するペインか」を新ヘルパ `isClaudePane` で判定。独自マーカーは Tabby のプロファイル正規化で落ちうるため、cwd と同じく確実に残る `options.args` に claude バイナリパスが焼かれているかで判定する(buildWorkspaceProfile=true / buildPlainProfile=false)。
  - glow: tick のペイン点灯条件に `&& isClaudePane(p)` を追加。素ペインは同一 workspace 内で別ペインの claude が完了しても光らない。
  - 既読化: `focusedPaneCwd` は非 claude ペインにフォーカスしても null を返す。素ペインを見ても claude 出力は既読化しない(「claude ペインを見て初めて既読」の意味を保つ)。
  - タブ単位の ● は cwd ベースのまま不変(素ペインは claude ペインと同 cwd なので ● の有無を変えない)。
  - hotkey 表示名 `New Claude pane...` → `New shell pane in current workspace`(id は据え置きでバインド維持)。
- 配布の教訓: プロジェクト `dist/index.js` は live(`~/Library/Application Support/tabby/.../dist/index.js`)と同一 inode(ハードリンク)。よって webpack はビルド時に live を直接書き換える。「webpack→live へコピー」「上書き前に .bak へ退避」という従来の手順は実態と食い違う。今回はビルド後にバックアップを取ってしまい .bak が新コードになったため削除した。今後ロールバックが要る場合はソースを戻して再ビルドする(本会話に全編集履歴あり)。反映には Tabby 再起動が要る。

## 2026-06-27 — タブの赤色を廃止し `●` のみに(ユーザー判断)
- 変更: 完了タブの `setIndicator` から `tab.color = ATTN_COLOR` の付け外しを削除。タブ単位の信号はタイトル頭の `●` のみに。サイドバーに出ていた赤い下線(=Tabby の tab.color 描画)が消える。
- 連動削除: 未使用化した `ATTN_COLOR` 定数と `origColor` マップを撤去。`origTitle` の退避/復元は維持。
- ペイン枠 glow(`.claude-attn` box-shadow, 赤)は別系統なので不変。今回はタブ色だけが対象。
- 配布: webpack→live へコピー。上書き前に `index.js.bak-pre-nocolor` へ退避(可逆)。反映には Tabby 再起動が要る。

## 2026-06-27 — 完了ペインの枠 glow(タブ色に加えてペイン単位の指標を追加)
- 追加物: claude 出力完了フラグが立ったペインの `.child` 枠を box-shadow で脈動 glow させる。タブ色＋`●`(従来)はワークスペース信号として残し、glow はその内側で「どのペインか」を示す加算指標。
- ペイン→DOM: `SplitTabComponent.viewRefs.get(pane).rootNodes[0]` が各ペインの `.child` 要素(Tabby 自身が attachTabView でここに click 等を張り、layoutInternal で focused/maximized クラスを toggle している `splitTab.component.ts`)。これを唯一の取得経路にし、viewRefs 無し(非 split タブ)は glow 対象外。
- なぜ別クラス(`.claude-attn`)+ 注入 `<style>` で inline style でないか: layoutInternal は left/top/width/height と focused 等のクラスしか触らないので box-shadow は競合しないが、脈動を keyframes で出すにはクラス＋stylesheet が要る。`z-index:5` で隣ペインより前に出し影が切れないように、`opacity:1 !important` で非フォーカスの .75 減光に負けないように。
- 既読化をタブ単位→ペイン単位に変更: 旧 clearState はタブを開いた瞬間に配下フラグを全消し。複数ペインだと「どれが終わったか」を見る前に消える。新方式は tick で「アクティブタブのフォーカスペインを最近接とするフラグ」だけ消す(focusedPaneCwd)。単一ペインなら従来と等価。
- ペインフォーカスはイベント購読でなく既存 1.5s ポーリング(tick)で検知。フォーカス移動の既読反映に最大 1.5s 遅延するが配管を増やさない設計を踏襲。activeTabChange では即 tick() して切替時の取りこぼしを消す。
- clearState は削除(役割は tick のペイン単位既読へ移管)。
- 配布: 従来どおり webpack→live へ手動コピー。上書き前に `index.js.bak-pre-paneglow` へ退避(可逆)。反映には Tabby 再起動が要る。

## 2026-06-27 — dispatch(初期プロンプト付き起動)を追加
- 追加物: ツールバー「Dispatch Claude task (TASK.md)」ボタン。task dir を選ぶ → その中の TASK.md を初期プロンプトとして claude タブを開く。
- buildWorkspaceProfile に `promptFile?` 引数を追加(約定: 引数1個 + launch 1行)。渡すと `claude --permission-mode auto "$(cat '<promptFile>')"` で起動。
- なぜ `$(cat ...)` 経由か: 多行・日本語・埋め込み `"` `'` `$` バッククォートを inline quote するとクォートが壊れる。コマンド置換の出力は再パースされず全文が単一 argv で届く。実 zsh 経路で argv 観測し検証済み($HOME もリテラル保持)。
- なぜ argv ベイクで sendInput でないか: claude TUI が ready になる前に sendInput するとレースで取りこぼす。プロセス起動時点で渡る argv はレース無し。sendInput は走行中への追い投げ専用(既存の clear-line / 用途)。
- なぜ ephemeral(config 非保存)か: dispatch は `openNewTabForProfile` で即オープンし config.store には足さない。プロンプトを焼いた profile を永続化すると毎回再実行され config.yaml が汚れる。create()(＋ボタン)は永続化する別経路。
- group: dispatch profile は `tasks`(workspaces でなく)。独立タスクは workspaces グループの一員でない(スキル側 A: 独立タブ)。
- ビルド/配布: webpack(node は /opt/homebrew/bin)。live(`~/Library/Application Support/tabby/plugins/node_modules/tabby-claude-status/dist/index.js`)へ手動コピー。上書き前に純正を index.js.bak-prebake へ退避(可逆)。Tabby は起動時ロードゆえ反映には再起動が要る。

## 2026-06-28 — glow を真にペイン単位化(全ペイン点灯／一瞬で消える の同時解消)
- 症状(ユーザー報告): グリッドの全ペインが赤く光る／クリック前に一瞬で消える。
- 根本原因(一点): 状態のキーが cwd だけ。グリッドは buildGrid が同一プロファイルを splitTab 複製するため全ペインが同 cwd を共有。フック(`tabby-claude-hook`)は `sha(cwd)` をキーにフラグを書き、tick の点灯も既読も cwd 一致で判定していた。ゆえに(1)1 ペイン完了で同 cwd の全ペインが点灯、(2)同 workspace の別ペインにフォーカスがあるだけで `focusedPaneCwd` 一致により次 tick(≤1.5s)でフラグが即消去 → glow が一瞬。コメントは「ペイン単位」を称していたが実体は cwd 単位だった。
- join キー: ペインの pty(zsh)の pid。`buildWorkspaceProfile` の起動コマンドに `export TABBY_PANE_PID=$$` を追加。この zsh は node-pty が直接 spawn したプロセスで、`$$` = `pane.session.pty.getPID()`(Tabby 側)と同値。env は claude→フックへ継承される。実プロセスで pid 一致を確認済み。
- フック: キーを `TABBY_PANE_PID`(あれば)に変更。中身は cwd を維持(タブ単位 ● が最近接 cwd 判定のため)。env 無い旧ペイン用に `cwd-<sha>` フォールバックを残す(タブ ● は出るがペイン単位にはならない)。
- プラグイン: ペイン→pid を WeakMap キャッシュ(`ensurePid`/`cachedPid`、getPID は async ゆえ裏で解決し次 tick で照合)。点灯は `litPids`(フラグ名=pid)との一致に変更。既読化は `focusedPanePid` 一致のフラグ「だけ」消去 → 当該ペインをクリック(フォーカス)するまで他ペインは光り続ける。タブ単位 ● は cwd ベースのまま不変。
- 検証状況: ビルド通過、フックの pid/フォールバック両経路を実機シェルで確認。未検証=実 Tabby での glow 挙動。反映には(a)Tabby 再起動でプラグイン再ロード、(b)workspace を作り直して新ペインに env を焼く、の両方が必要。現存の走行中ペインは旧コマンドゆえ env を持たず、ペイン単位化は適用されない(タブ ● のみ)。

## 2026-06-28 — pid join 実装の外部レビュー(ChatGPT)反映: 堅牢性 must-fix を適用
- 経緯: 上の pid 化実装を chatgpt-web で第三者レビュー。「方針は正しいが無条件採用は不可」。
- 適用した修正:
  - cache invalidation: `panePid` を `WeakMap<pane,{pty,pid}>` に変更。`cachedPid`/`ensurePid` は pty 同一性を見て、restore/reconnect で `session.pty` が差し替わったら失効・再解決する(古い pid の誤マッチ防止)。
  - stale フラグ / OS の pid 再利用: tick で numeric フラグの pid が「生きている claude ペインの pid 集合(livePids)」に無ければ stale とみなし削除。ただし pid 集合が確定(settled = 解決待ちペイン無し)のときだけ削除し、起動直後など未確定の間は削除も点灯もせず保留(取りこぼし防止)。これで「閉じたペインの stale フラグがタブ頭 ● を残す」「pid 再利用で別ペイン誤点灯」を同時に解消。
  - hook: `TABBY_PANE_PID` を数値グロブ `<->` で検証(非数値はパストラバーサル悪用余地ありゆえ拒否し cwd-fallback)。書き込みを tmp+`mv -f` のアトミックに(plugin の途中読み防止)。`umask 077`＋`chmod 700`。
  - flagEntries: ドットファイル(`.tmp.*`)を skip。
  - 検証: ビルド通過。hook を実機シェルで確認(数値受理/`../evil`・`123abc` 拒否→fallback/tmp 残骸なし/clear 削除/dir 700)。
- 見送った指摘(理由):
  - birth-nonce 複合キー(pid+start_time): stale-prune(livePids 照合＋settled 削除)で pid 再利用は実用上塞がるため過剰。配管が増えるだけ。
  - STATE_DIR の namespace 分割(flags-pid/ flags-cwd/): cwd- prefix と numeric で既に判別可能。現状で破綻しない。
  - fallback cwd フラグの focus 既読化: fallback は env 無い旧ペイン用の degrade(タブ ● のみ)と割り切る。クリック既読は新 pid ペインでのみ。旧ペインは workspace 作り直しで pid 化されるため一過性。
  - dispatch の `"$(cat '<promptFile>')"` クォート脆弱性: 別系統・既知低リスク(task dir は ~ 配下で `'` を含まない、と既存 decision で確認済み)。本タスク(glow)の対象外。
  - `-i -c` で .zshrc 副作用: claude がユーザー env に依存するため意図的。トレードオフとして許容。

## 2026-06-28 — tabby-ime-fix: デバッグ/チューニング knob を live グローバル化(再起動コスト削減)
- 動機(ユーザー): 二重入力 fix の残存症状(長め・変換なしの確定でたまに2重)を測って直したいが、`DEBUG`/`ARM_AFTER_END_MS`/`DEDUP_COMMIT_MS` がビルド時定数のため、いじるたびにリビルド＋Tabby 再起動が要る。走行中の claude セッションごと落とすのが本当のコスト。
- 変更(`tabby-ime-fix/src/decorator.ts`): これら4値を単一グローバル `window.__imeFix = {debug, armMs, dedupMs, watchdogMs, cores}` に集約。`knobs()` で初回 lazy-init(デフォルトは旧定数と同値: 200/200/250/false)。全参照を「呼び出し時に G から読む」形にしたので、DevTools console で値を書き換えると次キーストロークから即反映。patch した xtermCore は `G.cores` に登録(console から個別 core を突けるように)。
- これで測定→チューニングのループが再起動ゼロになる: `__imeFix.debug=true` で計測、`__imeFix.armMs=600`/`dedupMs=600` 等を生で動かして当たりを探し、確定値だけソースに焼く。コストは「この live-knob 化を仕込む一回の再起動」だけで、それも次の自然な再起動に相乗りでよい。
- 配布: webpack 成功(3.84KiB)。live(`~/Library/Application Support/tabby/plugins/node_modules/tabby-ime-fix`)は本 project への symlink ゆえ手動コピー不要。dist に `__imeFix` 焼き込み確認。反映は次回 Tabby 起動時。
- 不変: dedup ロジック本体(世代スコープ first-send-wins / looksLikeTextCommit / watchdog)は変更なし。窓値の実測・確定は依然ユーザーの再現待ち(今回はその計測を再起動なしで回せる土台を入れただけ)。

## 2026-06-28 — タブ頭 ● が「既読のはずなのに消えない」原因特定と修正(fallback フラグの clear 欠落)
- 症状(ユーザー報告+スクショ): 左サイドバーの workspace タブに ● が点いたまま。当該 workspace を開く(アクティブにする)と消えるが、離れると復活。「読んだはずなのに点いてる」。
- 原因(一次=実フラグ確認で確定): `~/.tabby-claude-state` に2系統のフラグが存在。
  - numeric(=pid)フラグ: 生きてる claude ペインの未読。focus 既読化(`Number(e.file)===readPid`)と stale 掃除(livePids 不在かつ settled で削除)の両方が効く。正常。
  - fallback フラグ(`cwd-<sha>` / 旧 bare-sha1; env 無いペインや旧 hook が書く): `Number()` が NaN ゆえ pid と一致せず focus 既読化で消えない。stale 掃除も numeric 限定で対象外。= 書かれるだけで二度と消えない経路。tabby workspace の `cwd-23717…`→tabby-claude-status がこれで、タブ ● を永久点灯させていた(アクティブ時のみ `tab!==active` guard で隠れる→離れると復活、が症状に一致)。さらに Downloads/pdftomd 等、閉じた workspace の残骸 fallback が堆積していた。
- 即時対応: 非 numeric フラグ8個を手動削除し幻の ● を解消(numeric の生存未読3個=agentic-engineering は温存)。再起動不要、次 tick で反映。
- 恒久修正(src/index.ts, 次回再起動で反映):
  - 既読化を2系統に再構成。numeric は従来通り readPid 一致で削除。fallback は「その workspace タブをアクティブにしている」ことを既読とみなし `nearestCwd(e.cwd) ∈ activeCwds` で削除。fallback は元々タブ ● のみを駆動する cwd 粒度の信号なので cwd 既読化と整合(ペイン glow の pid 精度は numeric 側で維持)。
  - lit 構築の fallback else 枝に stale 掃除を追加: `nearestCwd` が null(=開タブに不一致な残骸)かつ settled のとき削除。numeric の stale 掃除と対称。
- 不変: numeric=pid 経路(ペイン単位 glow / 生存未読 / pid 再利用ガード)は変更なし。タブ ● の cwd 粒度も維持。env を持つペイン(大多数)は元から fallback を書かないので影響なし。
- 配布: webpack 成功(34.9KiB)。live は project root への symlink ゆえコピー不要。反映は次回 Tabby 起動時。

## 2026-06-28 — bugs/ 再発防止レジストリを新設(ユーザー要望)
- 動機: 過去に踏んだバグの「ガードが今どこにあるか」を素早く引ける索引が欲しい。
- 構造(ユーザー判断): `bugs/` フォルダ。`README.md`(索引表＋潜在再破壊ベクター)＋1バグ1ファイル(B01–B13)。各ファイルは「症状/ガード/所在(シンボル名主体)/再発チェック/→decisions 日付」のみ。
- 役割分担: decisions.md が「なぜ/経緯」の一次(append-only ナラティブ)、bugs/ は派生索引でナラティブをコピーしない(ポインタで decisions を指す)。重複防止が設計の肝。行番号でなくシンボル名で所在を指す(編集ドリフト対策)。
- 運用規約(README に明記): 新バグを直したら (1) decisions に経緯 append、(2) bugs/ に1ファイル＋索引1行。ナラティブは decisions のみ。
- 初期収録: 既存 decisions＋現コードの突き合わせ監査(本会話)で確認した13件。潜在リスクとしてクロスファイル文字列契約(TABBY_PANE_PID / STATE_DIR が TS とフックに二重定義)を README に記載。

## 2026-06-29 — repo に CLAUDE.md を新設(修正後の再発チェックを必須化)
- 動機(ユーザー): repo にメモリが無かった。修正後に「過去バグの形に戻っていないか」を毎回必ず確認させる記載を入れたい。
- 作成: CLAUDE.md。最上位セクション「変更したら必ずやること」に、修正完了の前提として (1) bugs/README レジストリで過去バグ再発を確認、(2) ripple-check 観点、(3) 新バグは decisions＋bugs/ に二重記録、を必須として明記。
- 併記した repo 固有事項: 踏みやすい地雷(pid/cwd を混ぜない=B04/B13、クロスファイル契約、package.json 必須キー=B01)、メモリの役割(decisions=一次/bugs=派生索引)、ビルドと反映の事実(symlink live・リビルド≠反映・node パス・フックは別管理・config 直編集の race)。
- 方針: bloat を避け前向き指示に限定。グローバル governance はそのまま適用、衝突上書きは現状なし。

## 2026-06-29 — claude ペインに番号バッジ(自動連番)を追加
- 動機(ユーザー): 6ペイン常用で claude を見分けたい。「claude code たちに名前を付けられるか」。
- 制約の確認: グリッドは buildGrid が同一プロファイルの recovery token 複製で割るため、6枚とも name/cwd が同一=区別する素性が元から無い。Tabby の split グリッドはペイン毎のタイトルバーを描かず、disableDynamicTitle:true なので claude のタイトル更新も塞いでいる。→ 標準まかせ不可、描画で出すしかない。
- 選択(ユーザー判断): 名前の出どころは「自動の連番」。手動命名/claude タイトル拾いは不採用(前者は命名UI追加、後者は disableDynamicTitle 解除＋claude 挙動依存で不安定)。
- 実装(src/index.ts): glow と同じ machinery に相乗り。injectGlowStyle に `split-tab > .child[data-claude-label]::before { content: attr(data-claude-label); ... }` を追加(左上の小ピル、ATTN 色半透明、z-index:10、pointer-events:none で端末上に重ねクリック素通し)。setPaneLabel(el,text) を新設し変化時のみ data 属性を書く。tick の glow ループで isClaudePane ペインのみタブ内出現順 1..n を振り、labelEls で stale を毎 tick 掃除(glowEls と対称)。素ペイン(⌘D)は isClaude=false ゆえ番号なし(B09 と整合)。
- 不変: glow/●/既読の pid・cwd 判定(litPids/litCwds/readPid)には一切触れていない(B04/B13 非抵触)。クロスファイル契約も未接触。永続化なし(ephemeral DOM、tick 再計算)。
- 性質: 番号は getAllTabs 出現順の位置ラベルなので、途中のペインを閉じると繰り上がる(連番の仕様として許容)。
- 配布: webpack 成功(index.js 37.4KiB、dist に data-claude-label 焼き込み確認)。live は project root への symlink ゆえコピー不要。反映は次回 Tabby 起動時。

## 2026-06-29 — 番号バッジに手動命名(右クリック改名)を追加
- 動機(ユーザー): 自動連番に加え、ペインに自分で名前を打ちたい(「名前ってどうつけるんだ」)。
- 実機調査で確定した部品: Tabby 本体が `PromptModalComponent`(value/prompt を持つテキスト入力モーダル。ok→close({value}) / cancel・dismiss→null)と `TabContextMenuItemProvider`(getItems(tab,tabHeader)→MenuItemOptions[])を export。`@ng-bootstrap/ng-bootstrap` の NgbModal は builtin プラグイン(settings/local/ssh 等)が全て commonjs external で使用=プラグインに露出済み。よって external 追加で安全に乗れる(B01 のロード失敗リスクなし)。
- 選択(ユーザー判断): トリガは右クリックメニュー。hotkey 案は不採用。
- 実装(src/index.ts): PaneRenameMenuProvider を新設し TabContextMenuItemProvider に multi 登録。getItems で右クリック対象の claude ペイン(split ならフォーカス中、端末上なら leaf 自身)を解決し、claude のときだけ「ペイン名を変更」を出す。click→PromptModalComponent を開き、pty.getPID() の pid をキーに module-level `PANE_NAMES`(pid→名前)へ格納。空入力は delete=番号へ戻す。描画は module の tick がポーリングで拾い、badge を `PANE_NAMES[pid] || タブ内連番` に切替。
- DRY: claude 判定を自由関数 `isClaudeArgs` に一本化し、module の isClaudePane は委譲(provider と二重定義しない)。
- 永続化はしない(セッション内のみ): 6ペインは1プロファイルの複製クローンで pid は再起動で変わり安定IDが無い。再起動を跨いだ命名保持は grid 生成時の固定ID焼き込みが要る別改修として保留(トリガ=ユーザーが「再起動で消えるのが不便」と言ったとき)。
- 配線: declarations.d.ts に tabby-core の2 export と @ng-bootstrap の NgbModal を追加、webpack externals に @ng-bootstrap を追加。
- 不変: glow/●/既読の pid・cwd 判定(litPids/litCwds/readPid)、STATE_DIR、クロスファイル契約は未接触。バッジ自体の自動連番(前エントリ)も据え置き。
- 配布: webpack 成功(index.js 41.1KiB)。live は symlink。反映は次回 Tabby 起動時。

## 2026-07-01 — CJK 描画 ghost を掃く手動 redraw hotkey を追加
- 動機(ユーザー観測): Tabby は日本語/CJK 全角セルの描画に既知の弱さがあり(Tabby #6479 系: 矢印移動で全角に縦線 ghost が残る)、「別 workspace へ切替→戻る」だけで表示が元に戻る=バッファは無傷で on-screen の paint だけが stale、と切り分けた。往復の代わりに repaint を一発蹴ればコマンド化/自動化できる、という着想。
- 裏取り: WebSearch で #6479(全角 ghost, フォント非依存, 他ターミナルでは出ない)/#11013(サードパーティ IME で記号 commit 不良)/#6119(全角化け)を確認。根は xterm.js の CJK/IME サポートの薄さで、Tabby 側で放置されている構造。入力側は既存 tabby-ime-fix が担当、今回は描画側。
- 第二意見(ChatGPT に repo 読ませ consult): 到達路は pane.frontend→frontend.xterm。全角 ghost の本命は glyph atlas(テクスチャ)の腐りなので clearTextureAtlas() を先に叩き、refresh の「セル再描画」だけでは atlas が残る点を確認。タブ切替戻り相当は renderService.clear()+handleResize()。resize nudge(cols±1)は Claude/Ink TUI に副作用が出るので最後の砦=今回は不採用。
- 選択(ユーザー判断): まず手動 hotkey(コマンド化)。効いたら自動化だが、描画崩れをプログラムから検知する術が弱く、1.5s tick に毎回混ぜるのは負荷/チラつきで筋が悪いため自動は保留。
- 実装(src/index.ts): HOTKEY_REDRAW を新設(provide / ConfigProvider.defaults.hotkeys=B02 ガード / hotkey$ 分岐 / platformDefaults 据え置き=B03)。素ペイン掴みを focusedPane() に切り出し sendToFocused と共有(focusedPanePid は claude 限定＋pid 用で別物ゆえ統合せず)。repaintFocused() は frontend.xterm を取り、効きそうな順に多段総当たり(全 try/catch): clearTextureAtlas(xterm/webGL/canvas)→ frontend.reactivate → renderService.clear/handleResize → xterm.refresh → RAF で refresh 再押し。当たった段を console.log(ran) で出す。
- 対象は claude 判定なしの任意フォーカスペイン(素の zsh も CJK 崩れするため)。ここが focusedPanePid の claude gate と設計が違う理由。
- 不変(ripple-check): glow/●/既読の pid・cwd 判定(litPids/litCwds/readPid=B04/B05/B13)、isClaudePane gate(B09)、STATE_DIR、クロスファイル契約(TABBY_PANE_PID)は未接触。repaint は tick と完全独立で pty/バッファに一切入力しない。
- 残骸/性質: private 内部(xterm._core._renderService, _renderRows 相当)依存は Tabby/xterm バージョンで壊れうる=再破壊ベクター。全 try/catch＋ran ログで無害化し、実機で「どの段が実際に ghost を消したか」を確定→不要段を削る、を次アクションとする(トリガ=実機確認)。bugs/README「要注意」に一行追記。
- 配布: webpack 成功(index.js 46.5KiB)。live は symlink。反映は次回 Tabby 起動時。hotkey は既定未割当(ユーザーが Settings で任意キーを当てる)。

## 2026-07-01 — 大改修: 6分割グリッド → セッション=フルタブ + タブヘッダ glow(ハード改行問題の構造的解消)
- 動機(ユーザー観測): Claude Code(Ink TUI)は印字時点の端末幅に自前でハード改行を焼く。6ペイングリッドは各 ~47 桁と狭く、⌘-Enter(pane-maximize)で後から広げても xterm.js はアプリのハード改行をリフローできず過去出力は狭いまま。GUI(claude.ai)が伸縮追従するのは論理テキスト保持+都度レイアウトだからで端末には移植不可。フルスクリーン再描画は重い。→「後から広げる」でなく「最初から読む幅で焼く」に方針転換。
- 設計判断(grill-me で一問一答、根から確定):
  - 根: 同時可視(6枚を生で眺める周辺視)を捨てる。セッション=独立フルウィンドウ タブ、表示1枚、完了でタブヘッダ(=左サイドバー切替バー)を光らせ「光った所だけ見に行く」。
  - 完了 identity=案B(pid→タブ)。フックの TABBY_PANE_PID / ~/.tabby-claude-state 契約は不変、当て先をペイン要素→タブヘッダへ。cwd ベース(案A)は同cwd 2タブ衝突ゆえ不採用。
  - glow 描画=案Y(tab-header DOM に CSS クラス)。customTitle は書き換えない(B10 の ● 前置+origTitle 退避を撤去)。
  - 命名=P1(純正ダブルクリック改名、ephemeral)。自作命名UI(PANE_NAMES/PaneRenameMenuProvider/PromptModal)撤去。再起動保持(P2)は deferred(トリガ=再起動消失で実際に困ったとき)。
  - 生成=C1(ephemeral・config 非永続)。create() は「dir 選択→素タブ1枚」。pickPaneCount/PANE_CHOICES/buildGrid 撤去。
  - アクション: インタラクティブは「素タブ(TABBY_PANE_PID 焼き, claude 自動起動なし)」1本。初回の特別扱い廃止。claude 焼きは dispatch(TASK.md)だけ残す。「タブ足す=claude も足す」は当初検討したが、素タブでも env を焼けば手起動 claude が拾えて光るため主アクションは不要、と収斂(ユーザー判断: 素タブでも glow は要る=そこで claude を育てるから)。
  - glow 駆動: 「claude を焼いたか(args)」でなく「claude が完了したか(flag)」。isClaudePane-by-args gate(B09)+番号バッジ撤去。素タブ手起動 claude も完了で光る。claude を一度も立てない素タブは flag ゼロで自動的に暗い。
  - split 撤去(将来 IDE 化/分割復活/自作エミュレーターは deferred、加算的に足せる)。
- リスク検証(実測+外部レビュー):
  - 最危険前提「背景タブがフル幅で焼くか」= Tabby core 実装で確定: 非アクティブタブは `.content-tab{position:absolute;width:100%;height:100%;left:-1000%}` で画面外へ飛ばすだけ(display:none でも detach でもない)→ 寸法保持 → FitAddon フル幅。新規タブは addTabRaw→selectTab で生成時に必ずアクティブ化=fit。
  - 実測テスト1 通過: 単一ペインのフルタブは背景でも 153 桁=窓フル幅を保持(ps+`stty -f /dev/ttysNN size`)。ResizeObserver 縮みリスクを主経路で否定。狭かった1枚は split 混入(⌘D 素シェル追加)で反例ではないと cwd で確認。
  - ChatGPT consult(nav.py, repo 読ませ)で実バグ発見: args gate を外すと tick の livePids が isClaudePane 限定ゆえ、素タブ手起動 claude の完了 flag の pid が「生存 pid 集合」に入らず stale-prune が自分で食う。→ 修正必須: livePids/pid 追跡/既読化を全ターミナルタブへ一般化(gate 撤去とセット)。他: tab-header[index] mapping は脆い(DOM 順=app.tabs 順の暗黙前提)→ 毎tick で header title と tab.title を突き合わせ不一致なら光らせず warn。env 焼きは exec 形(pid 保持)厳守。
  - テスト2(再起動復元の未 fit ケース)は defer。真リスクは復元のみ(作成経路は必ず fit)。保険として launch barrier(素シェル→cols 安定待ち→claude)を dispatch(背景自動印字)にだけ入れる。手起動タブは fit 済みゆえ不要。トリガ=復元後の狭焼けを実際に観測したとき barrier 拡張。
- 実装反映(src/index.ts): 上記の撤去と、buildPlainProfile への TABBY_PANE_PID 焼き、tick の全タブ pid 化・pid-first 既読・tab-header glow(mapping ガード付き)、injectGlowStyle を tab-header.claude-attn へ、dispatch の barrier。declarations/webpack から未使用(@ng-bootstrap/PromptModal/Selector/TabContextMenu)を除去。
- 再発チェック(bugs/README): B04/B13(pid-first、cwd は legacy 限定)、B05/B06(WeakMap{pty,pid} 維持・対象全タブ化)、B09(役割変更=flag 駆動へ)、B10(customTitle 不変)、クロスファイル契約(env 焼きは拡張のみ・フック不変)を実装後に確認。

## 2026-07-01 — scar-dict audit で発見した tabby-scroll-fix の潜在2件を修正
- 経緯: 横断失敗パターン辞書(~/.claude/scar-dict、teardown skill の audit モード)の初回実走を、辞書の導出元でない tabby-scroll-fix に当てた。既存14 entry を domain で選別して照合し、false-positive ゼロ(状態も pid も FS も持たない純フィルタゆえ correlation-identity/stale-cache/atomicity-io は non_applicability で自動除外、framework-contract は4キー揃いで pass)。同時に辞書が未保有のギャップ2件を炙り出した=audit→新パターンのループが閉じた。
- 発見1(B14): middleware の `data.includes('\x1b[3J'/'\x1b[2J')` は「トークンが1 chunk に収まる」前提。frontend.write は PTY read 単位で呼ばれ4バイトのトークンは境界で割れる→独立 match ですり抜け、直すはずの viewport ジャンプが断続復活。silent かつ再現困難な典型。
- 発見2(B15): attach が frontend 在時 + frontendReady$ の二経路で patchFrontend を複数回走らせうる。無条件ラップで write に層が積む。
- ripple-check(修正が変えた前提): B14 の carry buffer は frontend ごとの永続状態を導入する。よって B15 の二重 patch は「独立 carry が2つ→ストリーム混線・破損」に格上げされ、単なる perf リークから correctness 前提に変わった。→ 両方を一度に直すのが必須。B15 の冪等 gate が B14 の carry 単一所有を保証する。
- ガード: (B14) `createTerminalOutputFilter()` を frontend ごと1個、末尾がトークン前置(最大3)なら hold し次 chunk に prepend、emit は「トークン先頭になり得ない」部分のみ。(B15) `frontend.__scrollFixPatched` マーカーで patch を一度きりに。
- 検証: webpack 成功(index.js 2.79KiB)。carry ロジックを node で単体検証(scratchpad t.js): 3J/2J の chunk 分割・非トークン `\x1b[2K` の分割・byte 単位供給、いずれも pure(whole-string) と一致しデータ損失なし。実機反映は次回 Tabby 起動時(live は symlink、リビルド≠反映)。
- 既存バグとの関係: escape-seq のストリームフィルタを覆う既存バグは無し=過去バグ形の復活なし。最近接は B11(tabby-ime-fix の triggerDataEvent ラップ)で同じ monkeypatch 家族、B06(restore/reconnect で setup が再発火する家族)。
- 辞書への還元(loop 完走): 2件を scar-inbox から promote。B14→ atomicity-io-003(partial-view: chunk を完全トークンと誤認)、B15→ resource-cleanup-002(冪等でない setup がラッパをリーク)。source_type=own_bugfix / weight 1.0。
- メタ: 辞書が導出元でないコードへ転移し(false-positive 0)、かつ non_applicability フィールドが irrelevant entry の空振りを実際に止めた。設計時の「applicability/non_applicability が無い generalized_rule は説教bot に劣化する」の裏取りになった。

## 2026-07-01 — 大転換2: セッション=フルタブ を 2階層(workspace タブ内に複数ペイン切替バー)へ補正
- 経緯(ユーザー指摘): 同日の「大改修: 6分割グリッド→セッション=フルタブ」は、その根で「同時可視(複数 workspace を並べて眺める)を捨てる」判断をした。しかしこれはユーザーが求めた設計ではなかった。「この設計だと workspace をどう識別するのか」という指摘で露見。合意モデル(モックアップで確認)は 2階層: 左サイドバータブ=workspace 切替(1 workspace=1 cwd)、その中に複数ペイン(=複数 claude セッション、同 cwd)を持ち、表示は常に1枚・全幅。workspace タブ上部に「ペイン切替ボタン列」を描画し、完了したペインのボタンが光る。ペインが増えるほどボタンが増え、名前もボタンに出る。glow は2段(ユーザー確定): ペインボタン + そのペインを含む workspace の tab-header 集約(背景 workspace の完了を左サイドバーで気づける)。
- 07-01 大改修の技術的成果(全ペインをフル幅で焼く=ハード改行の構造的解消)は維持し、足りなかった「1 workspace 内の複数ペイン識別・切替層」を加算した。「同時可視を捨てる」の根だけを差し替え、フル幅焼きの成果は残す。
- Tabby 内部の確定事実(vendored tabby-core dist で裏取り, v1.0.197-nightly.1):
  - ネイティブ `SplitTabComponent` の split は「1枚フル幅・他は隠すがフル幅維持」を **できない**。`layoutInternal` が各ペインを ratio で幅分割し、`maximize` も 5/5/90/90 インセット(全幅でない)、非フォーカスは `opacity:.1` のみで狭いまま。さらに端末の FitAddon+ResizeObserver が host の computed width から cols を再計算するため、狭い箱は狭く reflow=ハード改行が復活する。→ ネイティブ split はこの用途に使えない。
  - 一方トップレベルタブは非アクティブ時 `.content-tab{position:absolute;width:100%;height:100%;left:-1000%}` で「全幅のまま画面外退避」する(=07-01 のフル幅焼きの正体)。この parking をペイン層で複製すれば全ペインが常に width:100% → cols 全幅 → ハード改行なし、が成り立つ。
- 設計判断: `SplitTabComponent` を継承した `WorkspaceTabComponent`(src/index.ts)を新設。
  - `layout()` を override し ratio タイルを完全バイパス。フォーカス中ペインを `left:0;width:100%;height:100%`、他を `left:-1000%`(全幅のまま画面外)に置く。隠しペインは left だけ違い computed width 不変 → ResizeObserver 不発。`focus()`/`maximize()`/`onAfterTabAdded` が全てこの override を呼ぶ。
  - `@Component` で再デコレート(selector `workspace-tab`、split-tab と別名必須)。template 上部にペイン切替ボタン列(`*ngFor` over `getAllTabs()`、click→`focus`、dblclick→`renamePane`、`+`→`addPane`)、下に `<ng-container #vc>`。親のライフサイクルが必要とする @ViewChild は `'vc'` のみと確認済み(ngAfterViewInit は `_recoveredState` を見るだけ、fresh は skip)。保険で `@ViewChild('vc') viewContainer` を再宣言。
  - `getRecoveryToken()→Promise.resolve(null)` で永続化を殺す(C1 ephemeral 維持)。永続化させると `SplitTabRecoveryProvider` が「素の ratio タイル SplitTab」として復元し、ボタンバーも全幅 layout も失う。再起動保持は将来の custom TabRecoveryProvider(deferred, トリガ=保持が欲しくなったら)。
  - `updateTitle()` を override しタブヘッダには workspace 名を出す(既定はペインタイトルの ' | ' 連結だが 2階層ではタブ=workspace)。
- glow 移設(検知は温存): 旧 module の tick+pid ロジックを `@Injectable() ClaudeStatusService` に逐語抽出。フラグ読取/`ensurePid`/`cachedPid`(WeakMap{pty,pid})/`livePids`/settled/numeric stale-prune/`litPids`/`litCwds`/`nearestCwd` fallback はそのまま。変更2点のみ: (1)描画先を tab-header の DOM-index マッピングから移し、`isPaneLit(pane)=cachedPid(pane)∈litPids` を公開してボタンが bind(tab-header 集約 glow は残すが、tab のいずれかのペイン pid∈litPids で駆動)。(2)既読化を「見えているペイン」に絞る(`visiblePanes`=`getFocusedTab()`)。旧 `activePids`=アクティブタブ全ペイン → 2階層では表示1枚なので焦点ペインのみ。これにより「workspace を開いただけ」では未閲覧ペインの glow が消えず、そのペインに切替えて初めて消える。厳密に pid-first を維持(cwd 既読化を pid 経路へ広げない=B04)。ペイン切替(`focusChanged$`)で `status.tick()` を即呼び、切替=既読を反映。
- 生成: `NewWorkspaceButtonProvider.create/dispatch` を書換。`tabsSvc.create({type:WorkspaceTabComponent, inputs})` → `app.addTabRaw(ws)`(openNewTab は素 SplitTab でラップするので不可)→ `newTabParametersForProfile` で第1ペインを `ws.addTab(pane,null,'r')`。in-body `addPane()` は同 cwd の素ペインを足す(env 焼き済みゆえ手起動 claude も光る)。dispatch も同じ workspace 器に載せボタンバーを持たせる(第1ペイン=claude 焼き)。
- ビルド/依存: `@angular/common`(CommonModule)/`rxjs`(Subject)を webpack external + declarations に追加。両方とも app.asar のプラグイン供給テーブルに `'@angular/common': __webpack_require__` / `rxjs: __webpack_require__` としてマップされ、ランタイム解決可能と確認。ssh-button-bar も同じ external 構成。webpack 成功(index.js 43.8KiB、`workspace-tab`/`WorkspaceTabComponent`/`ClaudeStatusService` を含む)。
- 再発チェック(bugs/README)実施: B01(package.json 不変)/B02(hotkey id は ConfigProvider に宣言のまま)/B03(platformDefaults={} 保持)/B04(pid-first 維持・cwd 既読化を pid へ広げない)/B05(numeric stale は settled 時のみ)/B06(WeakMap{pty,pid} 保持)/B09(numeric を litCwds に混ぜない・全ペイン env 焼き)/B10(表現は CSS クラス限定、tab.color/customTitle に触れない。renamePane の customTitle 書換はユーザー命名であって attention 残骸ではない)/B13(fallback cwd 既読化保持)/クロスファイル契約(ENV_PRELUDE/STATE_DIR/hook 不変)— すべて抵触なし。
- 新たな latent vector(実機未確認・bugs/README 要注意へ追記): (1)コンパイル済み `SplitTabComponent` の JIT 継承+再デコレートは本 repo 初。失敗点は @ViewChild('vc') の bind・super() DI・factory 生成で、いずれも緩和済みだが実機で初検証。(2)`layout()` override はペイン幾何(x/y/w/h)を設定しないため、split の空間ナビ(navigate)や maximize hotkey は実質無効化される(2階層ではボタンが主経路ゆえ許容)。
- 実機反映は次回 Tabby 起動時(live は symlink、リビルド≠反映)。実機検証(全幅 cols=`stty size`、ボタン切替、2段 glow、ephemeral)は未実施=別途必要。

## 2026-07-01 — 2階層モデル実機検証: workspace 生成が super() DI 引数不足でクラッシュ(B16 確定)
- 症状(実機・再起動後): ツールバー「New Claude workspace」→ dir 選択後に何も起きない。DevTools console に `TypeError: Cannot read properties of undefined (reading 'get')`、スタックは `new BaseTabComponent` → `new SplitTabComponent` → `new WorkspaceTabComponent` → `WorkspaceTabComponent_Factory` → `TabsService.create` → `openWorkspace`。create() 経路はダイアログまで到達しており(=プラグイン自体はロード済み)、タブ生成の component factory で失敗していた。
- 原因: 実物 tabby-core(app builtin dist)のコンストラクタは `SplitTabComponent(hotkeys, tabsService, tabRecovery, injector)` の**4引数**で、`super(injector)`→`BaseTabComponent` が `this.config = injector.get(ConfigService)` を呼ぶ。src/index.ts の WorkspaceTabComponent は `super(hotkeys, tabsSvc, tabRecovery)` と**3引数**しか渡しておらず、4番目 injector が undefined → `undefined.get`。JIT 継承+再デコレートで自前コンストラクタが親の DI を肩代わりするのに、Angular `Injector` を注入し忘れていた。07-01 大転換2 の設計時「super() DI」を失敗点候補に挙げていたが、必要引数を3と誤認していた(実 dist を読まず typings の見かけで判断したのが敗因)。
- ガード: `@Inject(Injector) injector: Injector` を constructor に追加し `super(hotkeys, tabsSvc, tabRecovery, injector)` へ。declarations.d.ts に `Injector` を追加。他の DI(hotkeys/tabsSvc/tabRecovery/profiles/cdr/status)は全て @Inject トークン注入ゆえ引数順の変更は無影響。
- 教訓(横断): コンパイル済み core クラスを継承して super() を呼ぶときは、typings の見かけでなく**実行される dist の constructor 実体**で引数の数・順序・末尾の injector 有無を確認する。Angular 系 core クラスは末尾に `Injector` を取り base へ流す形が定石。
- 検証: webpack 成功(super に injector が渡ることを built dist で grep 確認)。実機反映は次回 Tabby 起動。P0(2階層モデル起動)の再検証はこの後。
- 再発チェック(bugs/README): B04/B05/B09(pid/glow 未変更)・B10(タイトル/色未変更)に抵触なし。pid join 一次ロジックは無傷。

## 2026-07-01 — ハリボテペイン(症状1・4)の一次原因確定と修正: .ws-panes 高さ0 collapse
- 症状(ユーザー報告+スクショ 18:40): 2階層 workspace でペインは開くが「ペイントするがハリボテ、入力できない」。ペイン追加・切替でも見た目が変わらない。併せて「名前が workspace 名固定で変えられない」「勝手に別 workspace が光る」も報告。
- 調査(実 dist と照合): Tabby dist(builtin-plugins/tabby-core/dist/index.js)で SplitTab の CSS 契約を確認。実物は `:host{display:block;position:relative;flex:auto}` かつ `split-tab>.child{position:absolute}` で、ペインを中間ラッパ無しに `position:relative` の `:host` 直下へ絶対配置し、`:host` の実高(tab-body の flex column 内で flex:auto)から `.child{height:100%}` を解決していた。TabsService.create は `resolveComponentFactory(params.type)`→`factory.create(injector)`→`Object.assign(inputs)`(型指定生成は正当)。addTabRaw は `selectTab` でタブを active 化(→ ngAfterViewInit 発火し addTab の `initialized$` 待ちは解ける)。add() は `initialized$.toPromise()` 後に attachTabView。ここまで機構は健全。
- 原因(一次=確定): 当方の WorkspaceTabComponent はボタンバーを足すため中間ラッパ `.ws-panes{flex:1}` を挟み、その中に `.child` を絶対配置した。しかし `:host` は `display:block` のままだったので子の `flex:1` は無効。`.ws-panes` の in-flow 子は `#vc`(0px)だけ・実ペインは flow 外(absolute)→ `.ws-panes` が高さ0に collapse → `.child{height:100%}`=0 → xterm が高さ0で fit されハリボテ(症状1)。両ペインとも0高ゆえ left 入替の切替も無変化(症状4)。
- 修正(src/index.ts styles): `:host` を `display:flex; flex-direction:column; min-height:0`(flex:auto/position:relative は保持)。これで `.ws-bar{flex:none;height:40px}` と `.ws-panes{flex:1}` が生き ws-panes に実高が配られる。幾何ロジック(layout の width/height:100%)は不変ゆえ full 幅 cols も不変。webpack 成功(44.8KiB)、dist に flex-direction 反映確認。反映は次回 Tabby 起動。
- 登録: docs/bugs/17-ws-panes-zero-height.md + README 索引1行。既存「要注意」の「layout override がペイン幾何を捨てる」とは同じ `.ws-panes` だが別失敗(幾何未設定 vs 高さ0 collapse)。
- 未確定(要 DevTools console): スクショで ws-bar(40px)が判然としない点。CSS 上は block でも 40px 見えるはずで、view 非レンダor JIT 失敗の可能性は console でしか切れない。P0 検証時に `[claude-status]` ログ有無 / `resolveComponentFactory`・`No component factory`・`NG0`・`Cannot read properties of undefined (reading 'get')`(B16 再発)・`tab-header mapping mismatch` を確認する。
- 併走の別論点(未修正・別チケット化):
  - 症状2「名前が workspace 名固定」: buildPlainProfile/buildWorkspaceProfile がペインの `name` に workspaceName を渡すため同 workspace の全ペインが同名になる設計。素ペインの初期名は連番(pane N)にして workspaceName をペイン名へ流さないのが筋。CSS 修正後に dblclick 改名の実挙動を再検証。
  - 症状3「勝手に別 workspace が光る」: 現時点 `~/.tabby-claude-state` 空=赤 glow 条件なし(スクショの青縁は active タブの正規表示)。ただし同名タブ2枚だと tab-header の index↔app.tabs 対応を `headerMatchesTab` が区別できず誤点灯しうる(既存「要注意」の tab-header DOM index マッピングの具体化)。flag 1枚立てての実 repro が要る。

## 2026-07-01 — ペイン改名を window.prompt からインライン input へ(Electron 非サポート回避 / B18)
- 症状(ユーザー報告): 再起動で 2階層モデルの3点(JIT 起動・B17 ハリボテ解消・全幅)は実機 OK。だがペインボタンのダブルクリック改名が効かない。
- 原因: renamePane が `window.prompt()` で入力を取っていた。Electron renderer は window.prompt を非サポート(エラー投げ/空返し)で、try/catch＋`if(next==null)return` により無言終了していた。Tabby ネイティブのタブ改名も prompt でなくモーダル(RenameTabModal)を使うのを実 dist で確認。
- 選択: NgbModal を DI で引き込むより、ws-bar 内でボタンを インライン `<input>` に差し替える方式(自己完結・追加 DI 無し)。`editingPane`/`editingValue` を持ち、`*ngIf` で該当ボタンだけ input に差替。Enter=commit / Escape=cancel / blur=commit。commit は先頭で editingPane=null にして Enter→blur / Escape→cancel→blur の二重発火を早期 return で無害化。focus は差替後 `setTimeout(…,0)` で `this.element.nativeElement.querySelector('.ws-pane-edit')` を focus/select(BaseTabComponent が element を持つのを実 dist で確認)。
- 不変(ripple-check): glow/●/既読の pid・cwd 判定(litPids/litCwds/readPid=B04/B05/B13)、isClaudePane gate(B09)、layout 幾何(全幅焼き)、STATE_DIR、クロスファイル契約(TABBY_PANE_PID)は未接触。`pane.customTitle` 書換は従前どおりで B10 に抵触しない(ユーザー命名であって attention 残骸ではない。glow は pid∈litPids 駆動で customTitle 無関係)。
- 教訓(横断): Electron renderer では window.prompt/alert/confirm は使えない。ダイアログは Tabby の Modal かインライン input で出す。scar 候補。
- ビルド: webpack 成功(index.js 46.1KiB、ws-pane-edit/commitRename を含む)。live は symlink。反映は次回 Tabby 起動時。実機で改名が反映・再描画されるかは要確認(トリガ=次回再起動)。
- 登録: docs/bugs/18-window-prompt-electron.md + README 索引1行。

## 2026-07-01 — 2階層モデル 実機検証: P0 3点(JIT 起動 / B17 ハリボテ / 全幅)クリア
- ユーザー実機確認(再起動後): (1)「New Claude workspace」でボタンバー付き workspace タブが生成され起動する(JIT 継承+再デコレート+B16 の super injector が実機で通った=make-or-break クリア)、(2)B17 の :host flex column でペインが実高を持ち入力可・切替で表示入替(ハリボテ解消)、(3)全幅表示。3点いずれも OK。
- 残: ペイン改名が効かない指摘 → 同日 B18 で修正(window.prompt→インライン input)。実機反映は次回再起動。
- TODO: 上記 P0 3点を Active から除去(完了は decisions へ)。glow 2段/ペイン操作/ephemeral/scroll-fix の実機検証は Active 継続。

## 2026-07-01 — B18 ペイン改名 実機確認クリア(インライン input で入力反映)
- ユーザー実機報告: 再起動後、ペインボタンの改名が実際に入力・反映できた。B18(window.prompt→インライン input 差替)の実機確認トリガを閉じる。
- TODO: 「B18 改名の実機確認」を Active から除去。B18 レジストリ(docs/bugs/18)の再発チェックはそのまま維持。
- 残: glow 2段 / ペイン操作 / ephemeral / tab-header mapping / scroll-fix(B14/B15) の実機目視は Active 継続。

## 2026-07-01 — 2段 glow 実機確認クリア(ペインボタン+tab-header 点灯 / 既読消灯 / pid 分離)
- ユーザー実機報告: 2階層モデルの2段 glow が期待どおり動作。非表示ペイン完了でボタンと親 tab-header が点灯、切替で既読消灯、未訪問ペインは残光、同 cwd 兄弟ペインは巻き込まれない(pid 分離 B04/B09 が実機で保持)。
- 意味: 本 repo 中核の完了検知描画が 2階層改修後も pid/cwd を混ぜず機能することを実機で確認。B04/B09 の再発チェックはそのまま維持。
- TODO: 「2段 glow 検証」を Active から除去。

## 2026-07-01 — Cmd+D 分割の復活(cell モデル)+ same-workspace ペイン追加ホットキー
- 経緯(ユーザー要望): 「Cmd+D の split がたまに欲しい/今開いてるペインをその場で分割したい」+「workspace ではなく same-workspace にペインを足すコマンドも欲しい」。前者は deferred だった split/IDE化 の unblock トリガ(1タブ内でペインを並べたくなった)が発火。
- 事実確定(実 builtin dist, tabby-core): ネイティブ split hotkey(split-right 等)は config で全て空バインド=だから Cmd+D 無反応。だが split 機構自体は WorkspaceTabComponent が継承済みで生きている(未 override の ngOnInit の hotkey$ 購読が split-right→splitTab(focusedTab,'r')→addTab→layout() を回す。splitTab/layoutInternal/viewRefs/focusedTab も継承)。潰していたのは我々の layout() 上書きだけ(全 leaf を flatten し ratio 幾何を捨てていた)。
- 設計(cell モデル): switch-bar の切替単位を「this.root.children の直下要素=cell」と定義。cell は単独ペイン or Cmd+D 分割で生じた SplitContainer。layout() を書換え、focusedTab を含む top-level cell を特定し (a) 分割グループなら ネイティブ layoutInternal(cell,0,0,100,100) に丸投げ=実 ratio で side-by-side 表示、(b) 単独なら全幅表示、(c) 非焦点 cell の全 leaf は従来どおり left:-1000% 全幅 parking。switch-bar は leaf 単位のまま(分割中は2ボタンだがどちらも同 cell=同 side-by-side に切替わる)。glow(litPids/panesOf)は leaf 単位で無改修。焦点未確立時は cells[0] にフォールバック(全 parking で無表示になるのを防ぐ)。
- 代償(合意済み・バグではない): 分割 cell 内のペインだけ実 ratio 幅=狭 cols でハード改行が復活する。opt-in(明示 split 時のみ)で、通常の単独ペインは全幅 parking のまま無傷。
- #2 文脈依存 new-tab(Cmd+T 想定): ユーザー追加要望「Cmd+T は workspace 内ならペイン追加、外なら新規 workspace」。当初 claude-add-pane(常にペイン追加)で書いたが同セッションで claude-new-tab(smart)へ統合(重複2本より1本)。HOTKEY_NEW_TAB='claude-new-tab' を ClaudeHotkeyProvider.provide と ClaudeConfigProvider.defaults.hotkeys(空バインド、B02)に宣言、module の hotkey$ で newTabSmart→アクティブタブが addPane を持てば(duck-type)ペイン追加、無ければ NewWorkspaceButtonProvider.newWorkspace()(dir 選択→新規 workspace)。addPane は addTab(pane,null,'r')=新規 top-level cell(Cmd+D の nested split とは別経路)。DI: 単一 NewWorkspaceButtonProvider をツールバー(multi)と module 直注入で共有するため、クラス token を provide し ToolbarButtonProvider は useExisting で同一実体を指す(private create→public newWorkspace に改名)。ユーザー作業: Cmd+T を Settings→Hotkeys で claude-new-tab に割当(＋ネイティブ new-tab の Cmd+T を外し二重発火回避)、Cmd+D を native split-right に割当。config 直接編集は走行中 Tabby が上書きしうるため避け UI 経由。
- ripple-check(不変を確認): litPids/litCwds/readPid(B04/B05/B13)・isClaudePane gate(B09)・WeakMap{pty,pid}(B06)・customTitle/color(B10)・:host flex(B17)・super DI(B16)・rename(B18)・クロスファイル契約(TABBY_PANE_PID/STATE_DIR)いずれも未接触。B17 との整合: 分割 leaf は .child(position:absolute)のまま .ws-panes(flex:1)の実高から height:100% を解決、native は width/left を % で上書きするだけ=高さ0 collapse に戻らない。
- 新 latent(bugs/README 要注意 更新): (1)「layout override がペイン幾何を捨てる」は焦点 cell に限り native 幾何を復活させた=split navigate/maximize が焦点分割 cell 内で機能する形に更新。全幅 cols 不変は「単独/parked ペイン」に限定され、分割ペインは意図的に例外。(2)switch-bar は leaf 単位、layout は cell 単位=分割 cell が2ボタンに見える cosmetic mismatch。将来ボタンを cell 単位にするなら getAllTabs()→root.children へ。
- ビルド: webpack 成功(index.js 48.8KiB、layoutInternal 呼出/placePane/newTabSmart/newWorkspace/claude-new-tab/useExisting/focusedCell を dist に確認)。live は symlink=リビルド≠反映。実機反映と検証(Cmd+D で side-by-side・Cmd+T が文脈で分岐・分割ペインの stty cols・単独ペインが全幅維持)は次回 Tabby 再起動。

## 2026-07-01 — TODO 整理: ペイン操作/症状2・3 完了、tab-header mapping 監視を格下げ
- ユーザー確認: ペイン操作(＋で増加・切替で表示即入替)問題なし。症状2(ペイン名 workspace 固定)・症状3(別 workspace 誤点灯)いずれも解決。→ 3項目を TODO Active から除去。
- tab-header mapping mismatch 監視は Active 検証項目として不成立: warn は異常時のみ発火する防御ガード(headerMatchesTab、src/index.ts)で、正常なら永遠に出ない=「出ないこと」は不在の証明にならない。positive に効果確認する唯一の道は症状3と同じ能動 repro(同名タブ2枚で誤点灯を作る)だが症状3は解決済み。→ 監視は Active から落とす。ガード自体はコード据置(将来疑ったら能動 repro を Deferred で組む)。
- ephemeral は用語質問に回答(getRecoveryToken→null で再起動時に素 ratio SplitTab として復元させない設計)。実機の消滅/crash/素タイル非復活の目視は Active 継続。

## 2026-07-01 — Cmd+D / Cmd+T の config.yaml 配線 + 孤立 hotkey 掃除
- 症状: commit d603ffe で claude-new-tab / native split-right の実装・ビルドは完了していたが、Cmd+T・Cmd+D が無反応。
- 原因: 配線ステップ未実施。config.yaml で split-right:[](空)、new-tab:[⌘-T](native が ⌘-T を占有)、claude-new-tab は未割当。コードは待機状態でキーが来ていなかった。
- 対処(Tabby 停止状態で直接編集=書き戻し回避、bak 退避済): split-right→⌘-D、claude-new-tab→⌘-T、native new-tab→[] に解除。
- 併せて P2 の孤立掃除: claude-new-pane(⌘-D を占有し split-right と競合)/-top/-bottom を [] に。これらは source に無い orphan(grep 確認済)。⌘-D の二重割当を解消。
- 検証: ⌘-D・⌘-T とも config 内で一意(grep で 1 件ずつ)。hotkey id は src の HOTKEY_NEW_TAB='claude-new-tab' と一致。
- 残: 反映は Tabby 再起動が必要(起動時ロード)。実機確認(分割表示 / workspace 内外分岐)は再起動後に TODO P1 で。

## 2026-07-01 — Cmd+D split が Cmd+T と同型(parked ペイン追加)になる不具合の原因特定と修正(B19)
- 症状(ユーザー報告): 前配線後の初回実機で、Cmd+T は正常(workspace 内で switch-bar にペイン追加)だが Cmd+D が Cmd+T と同じ挙動になり、focused ペインが左右分割されず parked ペインが1枚増えるだけ。side-by-side が一切出ない。
- 一次原因(実 tabby-core dist 精読で確定): cell モデル(d603ffe)の前提「native split-right が root の1段下に入れ子 SplitContainer(=side-by-side する cell)を作る」が成立していなかった。連鎖:
  - `split-right` は `splitTab(focusedTab,'r')`→`addTab(newTab, focusedTab,'r')`(dist add())。add() は「side が親コンテナの向きと**非整合**なときだけ」入れ子 SplitContainer を作る(orientation 整合チェック)。
  - workspace root SplitContainer の既定 orientation は `'h'`(dist の `this.orientation='h'`)。`'r'`(横)は `'h'` root と整合するため入れ子を作らず、新ペインを root 直下の兄弟 leaf として挿入する。
  - さらに `layout()` 冒頭の `root.normalize()` は「親と同じ向きの入れ子コンテナ」を平坦化する。仮に 'h' 入れ子ができても 'h'≡'h' で潰れる。
  - 結果、split-right の新ペインは root 直下 leaf = Cmd+T(addPane の `addTab(pane,null,'r')`)が normalize 後に作るツリーと**完全同型**。layout() は cell(=root.children)を走査し、どの cell も単独 leaf(isSplit=false)なので focused を全幅・他を parking する switch-bar 挙動になり、`layoutInternal` の side-by-side 枝が一度も発火しない。
- 誤認の所在: d603ffe 設計時、native split-right が「焦点 cell 内に入れ子分割を作る」と想定したが、既定 'h' root に対し 'r' は整合ゆえ入れ子化せず root 直下兄弟になる。入れ子化するのは非整合の向き(既定 'h' root なら split-bottom 'b'、または 'v' root への split-right)だけ。typings でなく実 dist の add()/normalize/SplitContainer 既定 orientation を読んで確定(B16 の教訓「実行される dist の実体で確認」を踏襲)。
- 修正(src/index.ts): ペイン追加の side を module 定数 `WS_PANE_ADD_SIDE='b'` に一本化し、第1ペイン生成(openWorkspace)と addPane(Cmd+T)の両 `addTab(...,'r')` を `WS_PANE_ADD_SIDE` に置換。これで rewrap 時の root orientation が必ず `'v'` になり、Cmd+D の split-right('r')が非整合 → 'h' の入れ子 cell が生成され、'h'≠'v' ゆえ normalize を生き延び、focused cell が isSplit → `layoutInternal` で左右 side-by-side。Cmd+D は native split-right のまま(config 変更なし)。parked ペインは placePane が全幅絶対配置するので root 向きは視覚に無影響=switch-bar/全幅焼きの成果は不変。2サイトは単一定数で束ね「片方だけ 'r' に戻して再発」を相互参照コメントで封じた。
- ripple-check(不変を確認): glow/●/既読の pid・cwd 判定(litPids/litCwds/readPid=B04/B05/B13)・WeakMap{pty,pid}(B06)・isClaudePane 相当の leaf identity(B09)・customTitle/color(B10)・:host flex(B17)・super DI(B16)・rename(B18)・クロスファイル契約(TABBY_PANE_PID/STATE_DIR)いずれも未接触。変更は workspace root の構造 orientation のみで leaf(pane)identity は不変ゆえ glow 系に波及なし。ephemeral(getRecoveryToken→null)ゆえ root orientation は永続化されず再起動で持ち越さない=復元経路への副作用なし。
- 再発チェック(bugs/README): B17(:host flex/parking 幾何)は placePane/styles 未改修で非抵触。cell モデル latent(README 要注意)は本修正で「focused 分割 cell が実 ratio 幾何で side-by-side」= 設計どおり発火する形に更新。split ペインだけ狭 cols=ハード改行復活は opt-in の代償(バグでない)を維持。
- 登録: docs/bugs/19-cmd-d-same-as-cmd-t.md + README 索引1行(B19)。
- ビルド: webpack 成功(index.js 51.3KiB、dist に `WS_PANE_ADD_SIDE='b'` と2箇所の `addTab(pane,null,WS_PANE_ADD_SIDE)` を確認、残存 'r' の pane-add なし)。live は symlink=リビルド≠反映。実機反映と検証(Cmd+D で左右 side-by-side・Cmd+T は全幅 parked 追加・分割ペインの stty cols・単独/背景ペインが全幅維持)は次回 Tabby 再起動。

## 2026-07-01 — switch-bar を cell 単位に揃える(B19 の取り残し: 分割で「ペインも増える」不整合)
- 症状(ユーザー報告): B19 修正後の実機で Cmd+D を押すと「分割もされるし ペイン(バーのボタン)も増える」。分割 side-by-side は正常だが、上部 switch-bar のボタンが1個増えていた。
- 原因: cell モデル(d603ffe / B19)で layout() は `this.root.children`(=cell: 単独ペイン or 分割 SplitContainer)単位に移したが、ws-bar の描画は継承の `getAllTabs()`(leaf を再帰列挙)のまま取り残されていた。ゆえに Cmd+D で leaf が1枚増えると、分割グループが cell としてはボタン1個であるべきところ leaf 2枚ぶんの2ボタンに散り、どちらを押しても同じ side-by-side が出る(cosmetic だが「別タブが増えた」と読める)。bugs/README「要注意」に latent として既記載だった項が実際にユーザ視認された形。
- 判断: ユーザ選択で「cell 単位に直す(推奨)」。バー描画単位を layout() と一致させ、分割グループは常にボタン1個にする。
- 修正(src/index.ts): template の `*ngFor` を `getAllTabs()`(leaf)から `getCells()`(=`root.children`, cell)へ。cell 集約ヘルパを追加 — `cellIsSplit`/`cellTabs`(split は getAllTabs、単独は自身)、`cellActive`(focused leaf を含むか)、`cellLit`(cell 内いずれかの leaf が lit=glow を1個に集約)、`cellLabel`(分割は leaf タイトルを ' ｜ ' 連結、単独は従来 paneLabel)、`focusCell`(分割は中の focused/先頭 leaf を focus → focusedCell が SplitContainer になり layout が side-by-side を表示)、`renameCell`(rename は単独ペイン限定、分割グループ名は付けない)。Cmd+D の native split-right・layout()・placePane・幾何は未変更。
- ripple-check(不変を確認): glow は `isPaneLit`(litPids=pid 主経路)を leaf ごとに読み `.some()` で集約するだけ。pid/cwd 判定(B04/B09/B13)・litCwds への numeric 混入・WeakMap{pty,pid}(B06)・customTitle/color(B10)・:host flex(B17)・super DI(B16)・rename input 差替(B18)・クロスファイル契約(TABBY_PANE_PID/STATE_DIR)いずれも未接触。leaf identity 不変、集約は表示層のみ。ephemeral(getRecoveryToken→null)ゆえ永続化・復元経路に副作用なし。
- 再発チェック: バー描画を `getAllTabs()`(leaf)へ戻さない(戻すと本症状が再発)。root へペインを足す経路は `WS_PANE_ADD_SIDE`(B19)を使い root='v' を保つ。
- 登録: bugs/README「要注意」の該当項を RESOLVED 07-01 に更新(所在=getCells/cellLit/cellActive/cellLabel/focusCell/renameCell)。新 B 番号は起こさず B19 の一部として扱う(同一 cell モデル改修の取り残し)。
- ビルド: webpack 成功(index.js 53.6KiB)。live は symlink=リビルド≠反映。実機検証(Cmd+D で分割グループがボタン1個・クリックで side-by-side・glow が1個に集約・Cmd+T は全幅 parked を1ボタン追加)は次回 Tabby 再起動。

## 2026-07-01 — switch-bar ラベルを最左ペイン代表に / Cmd+W は「1つ左」へフォーカス
- 経緯(ユーザー実機報告 2画像): (1)Cmd+D を重ねると switch-bar のボタン名が `main ｜ main ｜ … ｜ main` と全 leaf 連結でどんどん伸びる、(2)Cmd+W でペインを閉じると常に一番左のペインへ飛ぶ(分割 cell 内でも workspace の cell 間でも)。両方直したい。要望: ラベルは「基本的に一番左のペイン名を採用」、フォーカスは「消したペインの1つ左へ」。
- 事実確定(実 builtin dist tabby-core, /Applications/Tabby.app):
  - `SplitTabComponent.removeTab(tab){ parent=getParentOf(tab); …splice…; this.layout(); this.tabRemoved.next(tab); if(root.children.length===0){destroy()} else {focusAnyIn(parent)} }`。
  - `focusAnyIn(c){ c instanceof SplitContainer ? focusAnyIn(c.children[0]) : focus(c) }` = 削除ペインが属していたコンテナの**先頭(最左)leaf** に固定で飛ぶ = 報告の「一番左に戻る」の正体。
  - `focus(tab)` は末尾で `this.layout()` を呼ぶ(override 内で focus し直せば focusedCell 更新→表示追従)。
  - ペイン破棄は `tab.destroyed$ → this.removeTab(tab)` の単一経路(Cmd+W もプロセス終了もここを通る)。よって removeTab の override 一点で全経路を捕捉できる。
- 修正1(ラベル, src/index.ts cellLabel): 分割 cell の表示名を「全 leaf を ' ｜ ' 連結」から「先頭(最左)leaf の paneLabel 1本」に変更。ボタン自体は cell 単位で既に1個(getCells)なので、名前も最左1本で代表させれば足す度に伸びない。単独 cell は従来どおり。バー描画粒度(getCells の *ngFor)は不変ゆえ B19 系「leaf 枚数ぶんにボタンが散る」は非再発。
- 修正2(フォーカス, src/index.ts removeTab override): global `getAllTabs()` は cell を左→右、分割 cell 内も左→右に平坦化する並び。削除前に対象の index を取り「1つ左」の leaf(idx>0 なら all[idx-1]、最左を消すなら右隣 all[idx+1]=削除後の新・最左)を控える。super.removeTab で削除後、その leaf が残っていれば this.focus() し直す。最後の1枚なら super が destroy 済みなので target は getAllTabs に無く skip(try/catch で二重保険)。分割 cell 内・cell 間の両方で同じ規則が効く(平坦化順が視覚の左→右と一致)。
- ripple-check(不変を確認): 変更は (1)表示ラベル文字列 と (2)削除後の focus 先のみ。glow/●/既読の pid・cwd 判定(litPids/litCwds/readPid=B04/B05/B13)・litCwds への numeric 混入・WeakMap{pty,pid}(B06)・isClaudePane 相当 leaf identity(B09)・customTitle/color(B10)・:host flex(B17)・super DI(B16)・rename(B18)・WS_PANE_ADD_SIDE で root='v'(B19)・クロスファイル契約(TABBY_PANE_PID/STATE_DIR)いずれも未接触。focus し直しは通常のペイン切替と同じ focusChanged$→status.tick() の既読化経路を通るだけで新規副作用なし。leaf identity 不変。ephemeral(getRecoveryToken→null)ゆえ永続化・復元経路に副作用なし。
- 再発チェック(bugs/README 更新): cellLabel の RESOLVED 項を「最左代表」に更新(' ｜ ' 全連結へ戻さない)。removeTab は native focusAnyIn が最左固定=リセットベクターなので override 維持を「要注意」に1項追加(getAllTabs 平坦化順に依存)。
- ビルド: webpack 成功(index.js 53.2KiB、dist に override removeTab と cellTabs(cell)[0] を確認、cellLabel の全角 ' ｜ ' 連結は消滅)。live は symlink=リビルド≠反映。実機確認(Cmd+D 連打でラベルが伸びない・Cmd+W で1つ左へ遷移=分割 cell 内/cell 間とも)は次回 Tabby 再起動。

## 2026-07-01 — P1 実機確認4件を完了クローズ / P2 CAND-B を scar-dict へ移管
- 経緯: ユーザーが Tabby 再起動し、Active P1 の実機目視4件(Cmd+D split / Cmd+T new-tab / ephemeral / scroll-fix B14/B15)を「全部問題ない」と確認。
- クローズ: 4件とも実機確認トリガを満たしたため Active から除去(実装は既存の各 decisions エントリに記録済み。本エントリは「実機で閉じた」事実の記録)。ephemeral は Deferred ではなく Active の目視検証だった(getRecoveryToken→null 設計は既決、残っていたのは再起動での消滅/crash無し/素 ratio SplitTab 非復活の観察)=消滅・crash無しを確認して終了。Deferred の「名前の再起動保持」とは別物。
- 移管: P2「CAND-B 確定(frontendReady$ subject 型確認→resource-cleanup-002 の confidence 締め)」は scar-dict(横断バグ辞書)側の作業でプラグイン機能と無関係ゆえ、本 repo TODO から除去。タスクの本籍である ~/.claude/scar-dict/classes/resource-cleanup.md の 002 entry に open_question として明記(entry は既に confidence:high だが機構未裏取り=暫定である旨)。scar-inbox は未昇格候補の置き場ゆえ確定 entry の裏取りは inbox でなく entry 内 note に置く。
- 結果: 本 repo の Active は現状なし。

## 2026-07-03 — CJK 既知バグの調査を docs/cjk-issues.md に集約(自作エミュレーター準備)
- 動機(ユーザー): 「そろそろ自作エミュレーターの試作段階に移ろうと思う。そのためのドキュメント整理」。直前にスクショの文字化け(glyph atlas 腐り、decisions 2026-07-01 の redraw hotkey 対象)を再確認した流れで、日本語系バグを網羅調査する指示。
- 調査(WebSearch, upstream issue の一次確認): 5分類に整理 — ①描画(全角 ghost=Tabby#6479 / atlas 腐り=xterm 5.1.0 fix 後も再発報告 / WebGL+ligature)、②幅判定(Unicode 版詐称 #4753 / East Asian Ambiguous / grapheme cluster 非対応・絵文字幅)、③reflow(後付け実装の dangling cell・カーソル行非対応。Ink ハード改行はエミュレーターでは救えない=07-01 大改修と同根)、④IME(keyCode229 前提の脆さ / 候補窓位置ずれ / B11 二重入力)、⑤選択・コピー(クラスタ跨ぎ破壊)。
- 成果物: docs/cjk-issues.md 新設。各分類に「設計への含意」を付け、末尾を試作の設計チェックリスト(論理行一次バッファ・クラスタ格納・Unicode 版明示＋ambiguous トグル・グリフキャッシュ世代管理＋public flush・composition 中送信ゼロ・クラスタ単位選択)とした。外部 issue の索引はこのファイル、自前で踏んだ分は従来どおり bugs/ と decisions が一次(重複させない)。
- TODO 連動: Deferred の「split / IDE 化 / 自作エミュレーター」束から自作エミュレーターを分離し、試作着手を Active P2 に昇格(トリガ=ユーザーの本日の意思表明)。split / IDE 化は従来トリガのまま Deferred に残す。

## 2026-07-03 — 自作エミュレーター設計スパイク: ラウンド1(plugin 群)を agent 5体で探索し emulator-design.md を起票
- 動機(ユーザー): 「どんどん設計思想を詰めたい。参考対象はローカルの Ghostty / BridgeSpace と tabby plugin 3つ。優先は plugin。1対象ずつ 3〜5体の agent で探索して設計を詰めて」。
- 対象の確定: 「plugin の3つ」= live symlink されている tabby-ivymee-claude-status / tabby-ime-fix / tabby-scroll-fix(~/Library/.../plugins/node_modules の実体で確認)。Ghostty と BridgeSpace はソースでなく /Applications 配下の .app(バンドル解析の対象)。
- ラウンド1 実施: Explore agent 5体(状態モデル / IME / scroll-fix 出力系 / workspace レイアウト / governance 蒸留)を並列で当て、「外付けゆえの歪み → ネイティブならどう設計すべきか」の形で抽出。
- 収斂(docs/emulator-design.md に統合): 柱は5本 — ①Session(安定 id・固定全幅)と View(前面選択のみ)の一級分離、②論理行一次+クラスタ格納バッファ、③状態機械パーサ唯一入口+scrollback/viewport ポリシー層分離(follow-tail)、④世代スコープ単一送信の入力経路(preedit はオーバーレイ・wedge フラグ禁止)、⑤attention の Session 一級属性化+OSC 133/private OSC(現行のクロスファイル契約をプロトコルに格上げ)。
- 併せて「ネイティブ化で消える防御(pid ガード・FS 敵対防御・DOM index・B16〜B19 族)/ 本質難所として残るもの(chunk 境界・幅・Ink ハード改行・IME・冪等 setup)」の仕分けと、実機検証済み UX 判断(1つ左フォーカス・最左代表ラベル・cell=ボタン1:1・argv 渡し等)の引き継ぎリストを確定。
- 成果物の役割: emulator-design.md = 設計思想の集約(ラウンド2 Ghostty / ラウンド3 BridgeSpace を追記予定)。cjk-issues.md = 外部 issue 索引。二層構造は維持。

## 2026-07-03 — 設計スパイク ラウンド2: Ghostty.app(1.3.1)を agent 4体で解析し emulator-design.md に統合
- 実施: シェル統合・OSC 実物精読 / 設定サーフェス(+show-config 4091行) / CJK・IME・描画・アーキテクチャ調査 / バンドル・strings 解析、の4体。ローカルバンドル一次+公式 docs・作者ノートで裏取り。
- 主要な取り込み: ①OSC 133 A/B/C/D+シェル側 0/1/2 state 機械が attention プロトコルの雛形(実装テンプレ5点: CLOEXEC TTY fd / 冪等+deferred 初期化 / PS1 save-restore 注入 / zle 非破壊奪取 / OSC 7 三点掛け)。②配布形3原則(単一バイナリ静的リンク / 外出しは規約パスデータと OS 宣言契約のみ / env 名は本体が一元発行)= 現行 webpack+symlink+hook 三分割の silent breakage を構造的に消す形。③Surface は Session+View 密結合であり、うちの一級分離は libghostty-vt(ゼロ依存 VT エンジン)を Session 側の参照形とする。④PageList 型バッファの実踏み落とし穴3点(DECSC 非追従・容量オーバーフロー・pruning リーク)を初手の不変条件テストに。⑤IME はネイティブ NSTextInputClient 直実装でも「修飾キーで preedit 消失」(#4634)が未解決のバグ密集地帯=回帰プロファイル必須。
- 判断変更(cjk-issues.md §6 を注記修正): East Asian Ambiguous のユーザートグルは持たない。Ghostty 型の grapheme-width-method(unicode/legacy)2値+mode 2027 強制+grapheme 幅2セル上限に改める。根拠: Ghostty がフル grapheme 対応→wcswidth 前提のシェルが壊れ→2027 オプトイン折衷へ後退した設計史と、foot/Windows Terminal/wcwidth の2セル上限収斂。
- 設定思想: 三層構造(正しさ固定 / keybind 全開放 / プラットフォーム摩擦のみトグル)を採用。ユーザーの Ghostty 実設定(分割+zoom+jump_to_prompt、Quake 型)を既定 UX の一級ターゲットに。

## 2026-07-03 — 設計スパイク ラウンド3: BridgeSpace.app(3.4.6)を agent 3体で解析し emulator-design.md を完結
- 実施: shell-integration・状態ファイル精読 / Tauri バイナリ strings 解析 / 製品 Web 調査、の3体。正体は BridgeMind 社のローカル Agentic Development Environment(Warp 競合)。Tauri 2.10 = Rust コア(portable-pty)+WKWebView(xterm.js)、33.5MB 単一バイナリ。
- 主要な取り込み: ①Tauri は core/View 分離+単一バイナリ配布の実物証拠(ただし真実源が WebView 側に寄る二重管理は反転させ、VT 状態の真実源を core に置く)。②BRIDGESPACE_SESSION_ID の env 注入=Session 一級 id の同型実証(所有権検証まで)。③cwd は OSC 9;9 方言 → 受理側で 7/9;9 両対応。④外部ブリッジの口2つ(Session API+attention 独立イベントストリーム)と伝搬二層化(発生はインバンド OSC、配送はアプリ層認証チャネル・既定オフ)。⑤反面教師: document.title バックチャネル(回帰を自己告白)と、出力フロー制御に attention を混ぜた regression → 信号は専用チャネル分離。⑥資格情報の障害モデル(鍵のみ .bak 冗長化)、入口検証・履歴レダクト・crash sentinel。
- 統合結論を emulator-design.md 末尾に追記: core/View 分離を共通前提に実装候補は Ghostty 型(全ネイティブ)か Tauri 型、プロトコル初期集合、最初に書くテスト5種、配布原則。3ラウンド(plugin 群 / Ghostty / BridgeSpace)の探索はこれで完結。
- 残タスク: TODO Active P2「設計スパイク」は emulator-design.md を設計入力として次段(骨格の技術選定=Ghostty 型 vs Tauri 型の決定、最初のテスト実装)へ。

## 2026-07-03 — 設計スパイク ラウンド4: WezTerm を agent 3体で調査、幅方針を四段制御へ再改定・実装部品を確定
- 動機(ユーザー): 「描画は日本語完全対応が良い。WezTerm が対応していた気がする」。記憶の検証+参照追加としてラウンド4 を実施(日本語対応実態 / crate 再利用性 / ローカル実機の3体)。
- 検証結果: 表示(幅・grapheme)は裏付けあり — grapheme 単位カーソル+mode 2027 に 3 応答の先行組で、幅制御四段(unicode_version 明示 / 実行時 push-pop / cell_widths 個別上書き / ambiguous トグル)は端末随一。macOS IME は候補窓修正済みだが Ctrl 系競合・変換中 Ctrl+H(#7234)・System preedit 未実装が残存 =「完全」でなく「最も進んだ一角」。
- 判断変更(同日ラウンド2 の再改定): 幅は Ghostty 型2値から WezTerm 四段+2027 の上位互換へ。ambiguous は本質的に解決不能(端末とアプリの設定一致前提)ゆえ、既定 narrow+全段の逃げ道を持つのが日本語対応の実解。cjk-issues.md §6 の注記を更新。
- 実装部品の確定(段階採用): パーサ=vtparse+termwiz(公開 crate、chunk 境界を構造的に解決、フルスクラッチ不要)。wezterm-term まるごと採用は crates.io 非公開・API 非安定(#6663)で見送り、libghostty-vt への FFI も保守境界で見送り。Session/View/attention は自作(WezTerm mux も Ghostty Surface も「表示がサイズを決める」前提で柱1 と逆、非アクティブ pane の lazy リサイズ issue 群が裏付け)。描画は日本語最優先でネイティブ wgpu+HarfBuzz+差分 atlas を本命(参照=wezterm-gui/wezterm-font)、IME は WezTerm/Ghostty の残穴3点(修飾キー preedit 保持・IME 修飾配分・Builtin/System 切替)を差別化点に。
- 実機の発見: ユーザーは WezTerm を実運用中(~/.config/wezterm/wezterm.lua: gui-startup で workspace3つ+claude 自動起動、ファジー workspace 切替)。自作の既定 UX「宣言的 workspace 起動+claude 自動 spawn」を一級要件に昇格。一斉 spawn 直後の Force Quit 実績1件(状況証拠)から spawn の逐次化/失敗隔離も要件化。
- emulator-design.md: ラウンド4 節を追加し統合結論を「4ラウンド」版に更新(部品の段階採用・描画の本命・テスト5種に Ctrl+H と rewrap 境界カーソルを追加)。

## 2026-07-03 — 試作着手: 新 repo ~/Projects/hotaru を切り、不変則テスト3群 all green で骨格完成
- 経緯: 4ラウンド探索の統合(emulator-design.md)を受けユーザー「OK. やってみてください」。Rust 未導入だったため rustup で stable(1.96.1)を導入。
- 新設: ~/Projects/hotaru(仮名、glow コンセプト由来)。cargo workspace + crates/core(hotaru-core)。governance 四役(CLAUDE.md 筆頭地雷は「chunk 境界/冪等 setup/identity 分離/幅の申告実装一致」に差し替え、bugs/ は本質難所6棚を初手設置)。
- 実装: ingest(termwiz パーサ唯一入口)/ session(発番 id・固定 cols・OSC 133+private OSC 7773 駆動の attention 即時イベント)/ width(四段ポリシー)。不変則テスト13本(chunk 境界・ホスト wcwidth 突き合わせ・attention 即時性)が初回実行で全通過。
- 本 repo の役割変更: 設計探索の一次(emulator-design.md / cjk-issues.md / decisions 探索4エントリ)は当面ここに残し、hotaru 側 docs から参照。エミュレーター実装の TODO は hotaru へ移管、本 repo の Active は空に戻る(Tabby プラグイン自体の保守はこれまで通りここ)。

## 2026-07-03 — emulator-design.md / cjk-issues.md を hotaru へ移管(ポインタ化)
- 動機(ユーザー): hotaru を開くだけで実装再開できる状態にする(設計一次の分散解消)。
- 実施: 両ファイルの本文を ~/Projects/hotaru/docs/ へ移し、本 repo 側は移管先を示すスタブに置換。本 repo に残る一次は decisions.md の探索4エントリ(生ログ)。プラグインの CJK 描画バグを扱う際は移管先 §1 と 2026-07-01(redraw hotkey)を併読。

## 2026-07-03 — dispatch(TASK.md 自動起動)ボタンを撤去
- 動機(ユーザー): 「_dispatch いらないなもう。削除して良いと思う」。TASK.md を初期プロンプトとして claude を自動ベイク起動する2つ目のツールバーボタンは実運用で使われず、素の workspace(手起動)で足りていた。
- 撤去内容(src/index.ts): ①`buildWorkspaceProfile`(claude を argv ベイク起動する local プロファイル生成、dispatch 専用で他参照なし)、②`dispatch()` メソッド、③`provide()` の2つ目のボタン entry(weight 6)、④これに伴い孤児化した `CLAUDE` 定数。残す: `openWorkspace`(newWorkspace が使用)/ `buildPlainProfile` / `ENV_PRELUDE`。
- 併せて消えた設計要素: launch barrier(tput cols 安定待ち)は「claude を fit 前に自動起動する」dispatch 固有の防御で、手起動のみになった今は不要(素ペインは常に fit 済み)。既存コメントも「手起動ペインは fit 済みゆえ不要」と明記していた通り。
- 回帰チェック(bugs/README): B04 のガード=ENV_PRELUDE 内の `export TABBY_PANE_PID=$$`(pid join)は残った唯一の profile builder `buildPlainProfile` に温存。B09(素ペイン glow leak)も buildPlainProfile 側で不変。dispatch 撤去で復活する過去バグ形は無し。ENV_PRELUDE コメントの「手起動 or ベイク起動」は「手起動」へ更新。
- ドキュメント: CLAUDE.md 冒頭の機能列挙から「TASK.md dispatch」を除去。ビルド(webpack)通過。反映は Tabby 再起動時。
