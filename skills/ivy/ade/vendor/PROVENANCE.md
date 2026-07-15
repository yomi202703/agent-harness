# vendor 出自

- source: https://github.com/stablyai/orca @ cf7fb4f7bb370aa0a45314a7378313d76f53f4ee
- 変換: 相対 import 指定子に .ts を付加(Node native TS の拡張子必須要件)。本文は逐語。
- shim 2枚のみ抽出(runtime-types / worktree-lineage-types)── 理由は各ファイル冒頭。
- 再生成: `python3 scripts/vendor_orca.py <orca-clone>`

- main/runtime/orchestration/types.ts
- main/runtime/orchestration/db.ts
- main/runtime/orchestration/coordinator.ts
- main/runtime/orchestration/preamble.ts
- main/runtime/orchestration/lifecycle-reconciliation.ts
- main/runtime/orchestration/formatter.ts
- main/runtime/orchestration/groups.ts
- main/sqlite/sync-database.ts
- shared/orchestration-task-display.ts
- shared/agent-hook-types.ts
- shared/agent-hook-endpoint-file.ts
- shared/runtime-types.ts (shim)
- shared/worktree-lineage-types.ts (shim)
