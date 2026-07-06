# STATUS — Ivy(2026-07-07 セッション終了時点)

現在地: P1 done → dogfooding 中(既定 repo = ivy 自身)。owner の刺しを6巡畳み、UI・機構とも大きく動いた。commit 規約(成果物更新=commit)運用中 ── 全変更 commit 済み。

- 形(現在): 中:右 = 1:2 固定。右 = grill 常設(選択 repo の全 live view を pane-head の選択 box で切替・decision-* 優先・⚠旧世代付き・フォーカス復帰で自動リフレッシュ)。左 = overlay サイドバー(☰・repo 状態 notice + Files ツリー)。中央タブ = Files から開いた md/code/画像等のみ(view はタブに開かない)。
- 送信: 各 view の右下1個。送信成功が親へ 'ivy:sent' → workbench の自由記述が相乗り。添付3経路(ツリー D&D / OS D&D / 📎)。
- 刺し層: throughline/templates/strike-layer.js が単一 canonical(gen=2)。genre 差は <main> の data 属性。テンプレ・焼き済み view はマーカー内に逐語展開(rebake.py 手順4 が同期)、workbench は serve 時展開。旧世代 view は scan が gen_ok=false で検出し ⚠ 表示。
- queue の木(.ivy/decision-ivy-dogfooding.html): TODO.md と同期する面 ── 青6(doctrine 反映・P2 束の順番・rebake decision 対応・ivy logic 図・review genre・不足機能洗い出し)/ 橙5(Deferred・トリガ付き)/ 緑(履歴)。凍結しない。owner の回答待ち。
- serve: :8090(ivy)・:8078(lab)・:8079(throughline)稼働中 ── これらは session を跨いで生き続ける。
- watcher: 横断1本(全 repo の空 strikes)── session 終了で死ぬ。次セッションの再起動手順は CLAUDE.md。
- bugs/: 3件。lab_akatsuki の konkyo view 焼き直しはあちらの working tree に未コミットのまま(別 stream の判断に委ねた)。
- 次: 木の青6問への owner 回答 → 実装(/implement 積極委譲)。
