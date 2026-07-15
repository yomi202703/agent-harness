// shim: orca src/shared/runtime-types.ts から下記 export を逐語抽出(型連鎖が深く全文は持ち込まない)
// 抽出対象: RuntimeTerminalSummary

export type RuntimeTerminalSummary = {
  handle: string
  ptyId: string | null
  worktreeId: string
  worktreePath: string
  branch: string
  tabId: string
  leafId: string
  title: string | null
  connected: boolean
  writable: boolean
  lastOutputAt: number | null
  preview: string
}
