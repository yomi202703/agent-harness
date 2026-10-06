# B06 — restore/reconnect 後に古い pid で誤マッチ

- 症状: タブ復元や再接続の後、ペインが別のセッションになったのに古い pid で glow が誤判定される。
- 原因(要約): pid を pane だけのキーでキャッシュすると、同 pane に別 `session.pty` が入っても古い pid を使い続ける。
- ガード: `WeakMap<pane, {pty, pid}>` にして pty 同一性も持つ。ensurePid/cachedPid は `rec.pty === ptyOf(pane)` を確認し、pty が差し替わっていたら失効・再解決。async 解決後にも pty 同一性を再確認して古い pty の pid を焼き付けない。pidInFlight で二重発行抑止。
- 所在: ensurePid / cachedPid / panePid(WeakMap) / pidInFlight。
- 再発チェック: pid キャッシュを pane 単独キーに戻したら再発。pty 比較を消さないこと。
- decisions: 2026-06-28「pid join 実装の外部レビュー反映」(cache invalidation)。
