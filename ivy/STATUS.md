# STATUS — Ivy(2026-07-07 物理 fold 完了時点)

現在地: ivy は単体完結した。grill-me/throughline を skill として抹消し、機構と方法論を ivy が自前で持つ。偵察5体→plan→P1〜P5 を yolo で通し全 commit 済み。

- 単体完結(P1〜P3): 唯一の実行時依存だった strike-layer.js を ivy へ取り込み CANON 張替。render テンプレ(logic/briefing)・rebake も ivy 配下。方法論は reference/{decision-genre,logic-genre,poll-mechanism,aggregation}.md へ。SKILL.md は ai-wiki 薄い root(旧 grill/throughline のトリガを吸収)。grill-me/throughline 削除後も :8090 が単体配信することを実証。
- 参照張替: 旧 skill を名指した6 skill(factcheck/handoff/judge-loop/review-server/skill-shape/repo-shape)を ivy へ。global CLAUDE.md の view 層 doctrine も ivy へ。
- reviewserver は削除しない: judge-loop の GT 背骨(別物)。誤って削除リストに入れていたのを訂正。
- ivy 自身の logic 図: .ivy/logic-ivy.html を焼いた(節目 = 自分の仕組みを自分の logic genre で説明)。
- 未了(別パス・Deferred): 他プロジェクトの .lavish→.ivy 一斉改名(6 repo・稼働 server 2つを止めて各 stream が着手)。review genre の設計 grill(GT 台帳を poll が吸収できるかは要検討)。fold-worker 化(P0・token/起床の根治)。rebake を decision view にも通す(P0)。
- serve: :8090(ivy)稼働。:8078(lab)は稼働、:8079(throughline)は fold で停止した。
- 並行書き手あり: 同 repo に別 stream。strikes の二重畳み競合に注意。
