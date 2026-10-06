# B19 — Cmd+D 分割が Cmd+T(new-tab)と同じ挙動になる

## 症状
Cmd+D(native split-right)を押しても focused ペインが左右分割されず、Cmd+T(claude-new-tab / addPane)と同じく switch-bar に parked ペインが1枚増えるだけ。side-by-side が一度も出ない。

## 一次原因
workspace root(SplitContainer)の orientation が既定 `'h'` のままだった。tabby-core `add()` は「side が root の向きと**非整合**なときだけ」入れ子 SplitContainer を作る。`'r'`(横)は `'h'` root と整合するため入れ子を作らず新ペインを root 直下の兄弟 leaf にする。さらに `layout()` 冒頭の `root.normalize()` は親と同じ向きの入れ子を平坦化するので、仮に 'h' 入れ子ができても潰れる。結果、split-right の新ペインが Cmd+T(addPane)と同じ「root 直下 leaf」= parked 表示になっていた。cell モデル(focused cell が SplitContainer なら layoutInternal で side-by-side)の前提「split-right が入れ子 cell を作る」が root='h' では成立しない。

## ガード
ペイン追加(第1ペイン生成 openWorkspace / addPane)の side を縦 `'b'` に固定し、rewrap 時の root orientation を必ず `'v'` にする。これで split-right('r')は root と非整合 → 'h' の入れ子 cell が生成され、'h'≠'v' ゆえ normalize を生き延び、focused cell が isSplit → layoutInternal で左右 side-by-side。parked ペインは placePane が全幅絶対配置するので root 向きは視覚に無影響。

## ガードの所在(シンボル)
- `WS_PANE_ADD_SIDE`(= 'b')module 定数。2サイト同時保守の契約(相互参照コメント付き)。
- `WorkspaceTabComponent.addPane`(`addTab(pane, null, WS_PANE_ADD_SIDE)`)
- `NewWorkspaceButtonProvider.openWorkspace`(`ws.addTab(pane, null, WS_PANE_ADD_SIDE)`)

## 再発チェック
- ペイン追加の side を `'r'`(横)に戻さない。戻すと root が 'h' 化し split-right が入れ子を作れず本症状が再発する。
- 新たにペインを root へ足す経路を増やすときも `WS_PANE_ADD_SIDE` を使い root='v' を保つ。
- Cmd+D は native `split-right`(config.yaml)、Cmd+T は `claude-new-tab`。両者の hotkey 割当が入れ替わっていないこと。
- 実機: Cmd+D で focused ペインが左右 side-by-side(分割ペインは狭 cols=ハード改行復活は opt-in の代償・想定内)、Cmd+T は全幅 parked ペイン追加。単独/背景ペインは全幅維持(B17/cell モデル latent)。

## →decisions
2026-07-01(Cmd+D split が Cmd+T と同型になる不具合の原因特定と修正)
