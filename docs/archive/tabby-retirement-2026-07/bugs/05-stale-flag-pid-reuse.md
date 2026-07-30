# B05 — 閉じたペインの ● 残留 / OS の pid 再利用で誤点灯

- 症状: 閉じたペインの未読フラグがタブ頭 ● を残す。または OS が pid を再利用して別ペインが誤点灯。
- 原因(要約): numeric(pid)フラグが、対応ペイン消滅後も掃除されない/再利用 pid に一致してしまう。
- ガード: tick で「生きている claude ペインの pid 集合(livePids)」を作り、numeric フラグの pid が livePids に無ければ stale として削除。ただし pid 集合が確定(settled=解決待ちペイン無し)のときだけ削除し、未確定中は削除も点灯もせず保留(取りこぼし防止)。
- 所在: tick(livePids / settled / numeric stale 削除分岐)。
- 再発チェック: numeric フラグの掃除を settled ガード無しで行うと、起動直後に未確定の生フラグを誤削除。settled 条件を外さないこと。
- decisions: 2026-06-28「pid join 実装の外部レビュー反映」。
- 関連: B13(fallback 側の対称な stale 掃除)。
