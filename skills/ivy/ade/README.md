# ADE(Agentic Development Engine)── orca 実行系の移植

owner 決定 2026-07-08(Q-ade-scope=(b)・完全 yolo): orca の実行系を「コードごと」持ち込み、
ivy の器(tmux+git+単一 HTTP)に載せる。agent の会話は外 CLI のまま・注釈と意思決定は ivy の面。
足りなかったのは「会話に頼らず面だけで fan-out/worktree/採用/回収が回る背骨」で、それがこの ADE。

## 二階建て(orca の構造の翻訳)
- daemon(`ade/server.ts`・node・127.0.0.1:8123)── 台帳(OrchestrationDb)を単一プロセスで所有。
  workbench・worker CLI・agent hook の3種の客に HTTP で口を開ける。session を跨いで生きる常駐。
- 殻(workbench :8090)── `🐋 ADE` タブが `/api/ade/*` proxy 越しに台帳を可視化・操作する。
  真実は台帳(~/.ivy-ade/ade.sqlite3)であって画面ではない。

## vendor(逐語移植・`ade/vendor/`)
orca @ cf7fb4f から実行系を逐語コピー(唯一の機械変換=相対 import に .ts を付与・Node native TS の
拡張子必須要件)。出自と一覧は `vendor/PROVENANCE.md`。再生成 = `python3 scripts/vendor_orca.py <clone>`。
- 台帳: `runtime/orchestration/{db,coordinator,preamble,lifecycle-reconciliation,formatter,groups,types}.ts`
- SQLite 薄膜: `sqlite/sync-database.ts`(node:sqlite に載る)
- 契約: `shared/{orchestration-task-display,agent-hook-types,agent-hook-endpoint-file}.ts`
- 型 shim(全文は持ち込まず原文から機械抽出): `shared/{runtime-types,worktree-lineage-types}.ts`

vendor は改変しない。ivy 側の翻訳は全て vendor の「外」(runtime.ts / cli.ts / server.ts)に置く。

## ivy 側の翻訳(自前・vendor の外)
- `runtime.ts` = CoordinatorRuntime の tmux+git 実装。orca の daemon-owned PTY を「実行の所有=tmux」に
  翻訳。4動詞(create/send/list/wait)+drift probe に加え、採用(adopt=parent へ no-ff merge・remote 無し
  repo への PR 型翻訳)と回収(cleanup)。2026-07-08 の隔離喪失事故の教訓を全部ここに焼く(下記)。
- `stores.ts` = 系譜(WorktreeLineage・orca 型を逐語使用)と terminal 台帳の JSON 永続化(原子的 rename)。
- `server.ts` = daemon 本体。endpoint.env(orca の変数名を逐語)・hook 資産(claude --settings 外置きで
  worker の diff を汚さない)・coordinator run の所有・HTTP ルート。口: run/task/adopt/cleanup/gate・
  /spawn(coordinator なしで worker 1体)・/steer(worker 端末へ送信)・/messages(inbox banner)・/hook・/state・
  /ports(走行中 agent の LISTEN ポート検出 ── tmux pane の子孫 pid+cwd フォールバックを lsof と突き合わせ。
  UI は statusbar の Plug と右バー Ports タブ)。
- `cli.ts` + `bin/orca` = worker 用 CLI shim。preamble が worker に教える `orca orchestration {send,check,ask}`
  の実体(HTTP で daemon へ)。ask だけ実装が orca と違う(逸脱): thread 返信でなく decision_gate の
  resolve をポーリングして印字 ── 同じ台帳・同じ決着。

## 隔離の教訓(runtime.ts に焼いた不変条件)
- `tmux new-session` に `-A` を使わない(既存 session に付くと `-c` が無視され隔離が壊れる)。
- 作成後に pane の実 cwd を実測検証・不一致なら作り直し→駄目なら明示エラーで中止。
- worktree の base は現 HEAD(stale な origin/HEAD を配らない)。
- worktree とブランチは1つの作成単位 ── 中止時は両方戻す(片方残すと次の採番が壊れる)。
- `-t '=name'`(完全一致 prefix)は `display-message` の pane 解決を空にする ── session 名は素で渡す。
（詳細な症状は bugs/2026-07-08_*.md）

## e2e(全層 green・2026-07-08。置き場 = ivy/tests/)
- `tests/e2e_fake.ts` … orca core loop(DAG 昇格・dispatch・worker_done・retry・収束)を fake runtime で。
- `tests/e2e_runtime.ts` … 実 tmux/git に対して worktree 隔離+系譜・paste commit・adopt・cleanup。
- 実 agent 1周 … 実 claude を worktree に spawn → greeting.txt を commit → `orca orchestration send
  worker_done` が CLI shim 経由で台帳へ → coordinator 収束 → adopt(parent へ merge)→ cleanup。
- ブラウザ … `🐋 ADE` タブが台帳を描画(scratchpad/e2e_ade.py)。

## 運用の注意
- ade/ を編集したら daemon を落とす(`kill $(cat ~/.ivy-ade/daemon.pid)`)── 常駐は古いコードを
  握り続ける(bugs/2026-07-08_ade-daemon-code-staleness.md)。proxy は落ちていれば自動で立て直す。
- machine スコープの data は `~/.ivy-ade/`(repo をまたぐ ── fan-out はどの repo にも掛かる)。
  worktree は `~/ivy-worktrees/<repoName>/`(ivy 既存規約と同じ屋根)。
