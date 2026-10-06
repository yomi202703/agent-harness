# B17 — .ws-panes が高さ0に collapse しペインがハリボテ

- 症状(ユーザー報告+スクショ 07-01 18:40): workspace タブでペインは開くが「ペイントするがハリボテ、何も入力できない」。ペインを追加して切り替えても見た目が変わらない。
- 原因(一次=実 dist の CSS 契約と照合で確定): `WorkspaceTabComponent` の `:host` を `display: block` にしたまま、ペインを中間ラッパ `.ws-panes { flex: 1 }` の中に絶対配置していた。block 親では子の `flex: 1` は無効。`.ws-panes` の in-flow 子は `#vc`(0px アンカー)だけで実ペイン `.child` は `position: absolute`(flow 外)。→ `.ws-panes` が高さ0に collapse → `.child { height: 100% }` = 0 → xterm が高さ0で fit されハリボテ。切替(left 入替)しても両方0高で無変化。実物 `SplitTabComponent` は中間ラッパを挟まず `.child` を `position:relative` の `:host` 直下に絶対配置し、`:host{flex:auto}` の実高で解決している(dist: `:host{display:block;position:relative;flex:auto}` / `split-tab>.child{position:absolute}`)。ボタンバーを足すため `.ws-panes` を挟んだ瞬間に高さ伝播が切れた。
- ガード: `:host` を `display: flex; flex-direction: column; min-height: 0` にする。これで `.ws-bar{flex:none;height:40px}` と `.ws-panes{flex:1}` が生き、ws-panes に実高が配られる。
- ガードの所在: `WorkspaceTabComponent` の `styles` の `:host` ルール。
- 再発チェック: 継承元コンポーネントの template/レイアウトを差し替えるとき、ペインの高さ・幅が「どの祖先の実寸から解決されるか」を実 dist の CSS で確認する。中間ラッパを挟むなら、その親が flex container であること(または明示 position:absolute で実寸を配ること)。`:host` を block のまま flex child プロパティ(flex:N)を子に付けても無効。full 幅 cols(layout override の前提)も併せて確認。
- →decisions: 2026-07-01(ハリボテペイン: .ws-panes 高さ0 collapse)
- 関連: README「要注意」の「layout override がペイン幾何を捨てる」(同じ `.ws-panes` だが別失敗=幾何未設定 vs 高さ0)、B16(同 subclass の DI)。
