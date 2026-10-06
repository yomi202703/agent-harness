# B13 — タブ ● が既読でも消えない / 残骸が堆積

- 症状: workspace タブの ● が点いたまま。開くと隠れるが離れると復活。閉じた workspace 由来の残骸フラグも溜まる。
- 原因(要約): fallback フラグ(`cwd-<sha>` / 旧 bare-sha1。env 無いペインや旧 hook が書く)は `Number()` が NaN ゆえ pid 既読化に一致せず、stale 掃除も numeric 限定で対象外。= 書かれるだけで二度と消えない経路。
- ガード:
  - 既読化を2系統に。numeric は アクティブタブの pid(`activePids`)一致で削除(pid 精度維持)。fallback は「その workspace タブをアクティブにしている」ことを既読とみなし `nearestCwd(e.cwd) ∈ activeCwds` で削除(タブ ● は元々 cwd 粒度なので整合)。
  - lit 構築の fallback 枝に stale 掃除を追加: nearestCwd が null(開タブに不一致)かつ settled のとき削除。numeric の stale 掃除と対称。
- 所在: tick(既読化2系統 activePids/activeCwds / fallback の stale 掃除)。
- 再発チェック: fallback の既読化/掃除を消すと永久点灯が復活。重要: fallback の cwd 既読化を numeric(pid)側にも広げると B04(glow 一瞬で消える)が再発する — cwd 既読化は fallback 限定に留めること。
- decisions: 2026-06-28「タブ頭 ● が『既読のはずなのに消えない』原因特定と修正」/ 2026-07-01「大改修: full-tab + タブヘッダ glow」(readPid→activePids)。
- 関連: B04(pid 経路は触らない), B05(numeric stale 掃除と対称)。
