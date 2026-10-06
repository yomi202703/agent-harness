# bugs — 再発防止レジストリ

このフォルダは過去に踏んだバグの「再発防止ガードがどこにあるか」の索引。
decisions.md が「なぜ/経緯」の一次(append-only ナラティブ)で、ここはそれを**コピーしない**。
各バグは「症状 / ガード / ガードの所在(シンボル) / 再発チェック / →decisions の日付」だけを持つ。

使い方:
- あるサブシステムを触る前に、ここを grep して「その箇所に紐づく過去バグ」を確認する。
- 所在は行番号でなくシンボル名(関数/定数)主体。行は編集でずれるため。
- 新しいバグを直したら: (1) decisions に経緯を append、(2) ここに1ファイル追加＋下表に1行。ナラティブはここに書かず decisions を指す。

## 索引

| id | 症状 | ガード(要約) | 所在 | decisions |
|----|------|------------|------|-----------|
| [B01](01-plugin-not-loading.md) | プラグインが丸ごとロードされない | package.json に name/author/keywords/main、npm 衝突しない一意名 | package.json | 2026-06-28 |
| [B02](02-hotkey-not-bound.md) | hotkey を割り当ててもバインドされない | 全 id を ConfigProvider.defaults.hotkeys に宣言 | ClaudeConfigProvider | 2026-06-28 |
| [B03](03-safe-mode-platformdefaults.md) | 全プラグインがセーフモードで無効化 | ConfigProvider に `platformDefaults = {}` | ClaudeConfigProvider | 2026-06-28 |
| [B04](04-glow-all-panes-or-flicker.md) | glow が同 cwd 全体で点灯/一瞬で消える | pid join(env TABBY_PANE_PID＋litPids/activePids) | build*Profile / hook / tick | 2026-06-28, 07-01 |
| [B05](05-stale-flag-pid-reuse.md) | 閉じたペインの ● 残留/pid 再利用で誤点灯 | numeric は settled 時のみ stale 削除、livePids 照合 | tick | 2026-06-28 |
| [B06](06-stale-pid-pty-swap.md) | restore/reconnect 後に古い pid で誤マッチ | WeakMap{pty,pid}、pty 同一性で失効 | ensurePid / cachedPid | 2026-06-28 |
| [B07](07-hook-path-traversal-torn-read.md) | hook のパストラバーサル/途中読み | `<->` 数値検証、tmp+mv、umask077/chmod700 | tabby-claude-hook | 2026-06-28 |
| [B08](08-flagentries-temp-file.md) | アトミック一時ファイルを未読フラグと誤読 | ドットファイル skip | flagEntries | 2026-06-28 |
| [B09](09-plain-pane-glow-leak.md) | 素タブ/素ペインが glow/既読に混入 | flag 存在(pid∈litPids)駆動+全タブ env 焼き。numeric は litCwds に混ぜない | tick / buildPlainProfile | 2026-06-27, 07-01 |
| [B10](10-red-tab-color-leftover.md) | タブの注意表現がタイトル/色に残骸 | 表現は tab-header の CSS クラス限定、tab.color/customTitle に触れない | injectGlowStyle / setHeaderGlow | 2026-06-27, 07-01 |
| [B11](11-ime-double-input.md) | 日本語確定が二重入力 | 世代スコープ first-send-wins、制御列除外、watchdog | tabby-ime-fix/decorator.ts | 2026-06-28 |
| [B12](12-grid-one-pane.md) | グリッドが1ペインしか開かない (SUPERSEDED 07-01: グリッド撤去・latent) | openNewTabForProfile 戻り値の split/first 両対応 | (撤去済) | 2026-06-28, 07-01 |
| [B13](13-tab-dot-never-clears.md) | タブ ● が既読でも消えない | fallback フラグも active-tab で cwd 既読化＋stale 掃除 | tick | 2026-06-28 |
| [B14](14-scrollfix-split-escape.md) | scroll-fix: chunk 境界で割れた escape が素通り | frontend ごと carry buffer で跨ぎ match | scroll-fix/middleware.ts | 2026-07-01 |
| [B15](15-scrollfix-double-patch.md) | scroll-fix: frontend.write 二重 patch でラッパ積層 | __scrollFixPatched で冪等化 | scroll-fix/decorator.ts | 2026-07-01 |
| [B16](16-workspace-super-di-arity.md) | workspace 生成が super() DI 引数不足でクラッシュ | 実 dist の4引数に合わせ `@Inject(Injector)` を super へ | WorkspaceTabComponent constructor | 2026-07-01 |
| [B17](17-ws-panes-zero-height.md) | ペインがハリボテ(高さ0)で入力不可 | `:host` を flex column に。block だと `.ws-panes{flex:1}` が無効で高さ0 collapse | WorkspaceTabComponent styles(:host) | 2026-07-01 |
| [B18](18-window-prompt-electron.md) | ペイン改名が無言で効かない | Electron は window.prompt 非サポート。インライン input に差替 | WorkspaceTabComponent renamePane/commitRename | 2026-07-01 |
| [B19](19-cmd-d-same-as-cmd-t.md) | Cmd+D split が Cmd+T と同型(parked ペイン追加)になる | ペイン追加 side を 'b' 固定し root='v'。split-right('r')が非整合→入れ子 cell 生成 | WS_PANE_ADD_SIDE / addPane / openWorkspace | 2026-07-01 |

## 要注意 — 潜在的な再破壊ベクター(まだ事故ってないが設計ガードが無い箇所)

- クロスファイル文字列契約: pid join は `TABBY_PANE_PID` という env 名と `~/.tabby-claude-state` というパスを、プラグイン(TS, src/index.ts)とフック(zsh, ~/.local/bin/tabby-claude-hook)で**別々のリテラルとして二重定義**している。単一ソースが無いので片方だけ変えると無言で壊れる(フラグが書かれるが読まれない/逆)。言語が違い定数共有が効かないため、どちらかを触るときは必ず両方を直す。落とし所は相互参照コメント。関連: B04, B07.
- xterm private 内部依存(repaintFocused): CJK ghost 掃きの redraw hotkey は `frontend.xterm._core._renderService.clear/handleResize` 等の xterm.js private を叩く段を含む。Tabby/xterm 更新で無言で消えうる=再破壊ベクター。全段 try/catch＋`ran` ログで無害化済みだが、実機で効いた段を確定したら不要な private 依存段は削る。public は `xterm.clearTextureAtlas()` / `xterm.refresh()` のみ。→decisions 2026-07-01。関連: B02(hotkey 宣言), B03(platformDefaults)。
- tab-header DOM index マッピング(tick の tab glow): タブヘッダ要素を `document.querySelectorAll('tab-header')` を `app.tabs` 順に index マッチで解決している。Tabby は `*ngFor="let tab of app.tabs"` で描くので順は一致する前提だが、drag placeholder(`cdk-drag-placeholder`)割り込み・仮想化・複数ウィンドウ・pinned 等で DOM 順が app.tabs 順とズレると別タブを誤点灯する(=無点灯より悪い)。ガードとして毎 tick `headerMatchesTab`(header の textContent に tab.title が含まれるか)で照合し、不一致なら光らせず `console.warn`。所在: ClaudeStatusService.tick / headerMatchesTab / injectGlowStyle(`tab-header.claude-attn`)。→decisions 2026-07-01。関連: B10(表現は tab-header CSS 限定)。

- コンパイル済み core コンポーネントの JIT 継承+再デコレート(WorkspaceTabComponent): `SplitTabComponent` を継承し `@Component` を再デコレートして layout/template を差し替える手法は本 repo 初。壊れうる点は (a)継承した `@ViewChild('vc')` が自 template の `#vc` に bind するか(→ subclass で再宣言して緩和)、(b)super() の DI 引数(→ **B16 で実発火・修正済**: 実 dist の `SplitTabComponent(hotkeys,tabsService,tabRecovery,injector)` に合わせ `@Inject(Injector)` を4番目に渡す。typings の見かけで3引数と誤認すると `injector.get` で即クラッシュ)、(c)`tabsService.create` の `resolveComponentFactory` が factory を出すか(→ NgModule.declarations 宣言)。親 `ngAfterViewInit` が要求する @ViewChild は `'vc'` のみと確認済み(fresh タブは `_recoveredState` 無しで recover 分岐 skip)。Tabby/Angular 更新でこの継承が壊れると workspace タブが生成不能になる=再破壊ベクター。所在: WorkspaceTabComponent。→decisions 2026-07-01。

- layout override の cell モデル(WorkspaceTabComponent.layout): switch-bar の切替単位は `this.root.children`(=cell: 単独ペイン or Cmd+D 分割の SplitContainer)。焦点 cell が分割なら親 `layoutInternal(cell,0,0,100,100)` に丸投げ=実 ratio 幾何で side-by-side 表示(split navigate/maximize もこの焦点分割 cell 内では機能する)。焦点 cell が単独 or 非焦点 cell の leaf は width/height:100%・非表示は left:-1000% の全幅 parking。**全幅 cols 不変は「単独/parked ペイン」に限定**され、分割ペインは意図的に実 ratio 幅=狭 cols=ハード改行が復活する(opt-in の代償、バグではない)。壊れ方: parked 単独ペインで width が縮む(`.ws-panes`/祖先の parking 時縮小)とハード改行が想定外復活。実機で隠しペイン/背景 workspace の `stty size` が窓フル幅であることを確認する。所在: WorkspaceTabComponent.layout / placePane / styles(`.ws-panes > .child`)。→decisions 2026-07-01(cell モデル)。関連: 07-01 大改修(フル幅焼き)。
- switch-bar と layout の粒度一致(WorkspaceTabComponent, RESOLVED 07-01): 旧: ボタンは `getAllTabs()`(leaf)で回るが layout は `root.children`(cell)で回るため Cmd+D 分割 cell が leaf 枚数ぶんのボタンに散った(ユーザ報告「分割もされるしペインも増える」)。現: バーも `getCells()`(=`root.children`)で回し、分割グループはボタン1個。glow/active/label/focus は cell 内 leaf を集約(`cellLit`=いずれか lit、`cellActive`=focused leaf を含む、`cellLabel`=**最左 leaf の名前を代表として1本**(旧: 全 leaf を ' ｜ ' 連結。Cmd+D の度に伸びる指摘 07-01 で最左代表へ)、`focusCell`=中の focused/先頭 leaf を focus)。再発チェック: バー描画を `getAllTabs()`(leaf)へ戻さない(分割 cell が複数ボタンに散る本症状が再発)。cellLabel を全 leaf ' ｜ ' 連結へ戻さない(ラベルが伸びる)。所在: WorkspaceTabComponent template(`*ngFor let cell of getCells()`)/ getCells / cellLit / cellActive / cellLabel / focusCell / renameCell。→decisions 2026-07-01(cell モデル)。
- ペイン close 後のフォーカス先(WorkspaceTabComponent.removeTab): native `SplitTabComponent.removeTab` は削除後 `focusAnyIn(parent)` = 当該コンテナの**先頭(最左)leaf** に固定で飛ぶ(=「常に一番左に戻る」)。我々は「消したペインの1つ左」へ移すため removeTab を override し、削除前に global `getAllTabs()`(cell/分割とも左→右に平坦化)で1つ左の leaf を控え、super 後に focus し直す(最左を消したら右隣=新・最左、最後の1枚なら super が destroy 済みで skip)。再発チェック: override を外すと native の最左固定へ戻る。global getAllTabs の平坦化順が「視覚の左→右」と一致する前提に依存(cell 順=root.children 順、分割 cell 内=ratio 順)。破棄経路は destroyed$→removeTab の単一経路。所在: WorkspaceTabComponent.removeTab。→decisions 2026-07-01。
