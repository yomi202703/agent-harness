# STATUS — Ivy

## 現在地(2026-07-08 夜 ── 完全 yolo で ADE 再設計を実装・e2e 全層 green)
owner が完全 yolo を解禁(「orca のコードを b まで持ち込む・段階分けせず e2e まで一気」)。orca の実行系を
逐語 vendoring し、ivy の器(tmux+git+単一 HTTP)に載せる ADE を実装。spawn→台帳→worktree→採用→回収の
全周を実 agent 1体で通した。hotaru は owner が諦めた(won't do)・専用シェルは中身の後(順序は任された)。

## 何が動くか(実ブラウザ e2e 済み)
- ADE(orca 移植・新): ヘッダの 🐋 ADE 画面(📝 注記と全画面排他・owner 2026-07-08「同時に見えない・タブ切替」)。
  UI は orca 丸パクリ(monochrome & quiet・左レール=run composer+タスク+worker・行に AgentStateDot・右メイン=worker
  端末/run ログ)。台帳駆動の fan-out: task を積む→run で coordinator が worktree に worker を spawn→依存 DAG 解決→
  worker_done で収束→採用(parent へ no-ff merge)→回収。真実は ~/.ivy-ade/ade.sqlite3(daemon 所有)・殻は
  /api/ade proxy。実体=ade/(README が一次記述)。e2e: fake / runtime / 実 claude 1周 / ブラウザ(全画面 6/6)── 全部 green。
- agent 管制(自前・軽量): Agents 節の spawn/steer/kill・fan-out(orchestrate→compare→merge/cleanup)。
  ade/ と併存(軽い単発は自前・依存つき台帳は ade/)。
- 注記(lavish 代替): 刺し層 gen=12 = lavish chrome・注記カード・pill・Conversation 開閉・chat clear・
  範囲選択刺し・問い/刺しカウンタ・data-open 全範囲リンク。自由記述は完全退役。
- 決定面(ivy 固有・不変): grill 木・凍結・decisions/TODO 同期。
- 資料表示: xlsx(原型維持)・pdf・csv・md/code・画像。端末タブ・Cmd+数字。

## 次(TODO 参照)
- ADE の詰め: 依存 DAG を実 agent で・hook permission→クイックキー自動応答の配線・drift guard の実発火確認。
- 専用シェル(localhost ブラウザ): 中身(ADE)の後・webview+xterm.js・Tabby 機能移植・ペイン tear-out。
- P0 review genre 実装(akatsuki pilot の本丸4問への刺し待ち)。

## 器の実装
templates/{ivy-serve.py〔口一覧は冒頭・/api/ade proxy 追加〕・workbench.html〔🐋 ADE タブ〕・strike-layer.js〔gen=12〕}
+ ade/{server,runtime,stores,cli,paths}.ts + ade/vendor/(orca 逐語)+ ade/bin/orca + scripts/vendor_orca.py。
設計=_dev/architecture.md「ADE 再設計」。運用注意=ade/ 編集時は daemon を kill(常駐が古いコードを握る)。
