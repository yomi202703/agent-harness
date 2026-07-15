// shim: orca src/shared/types.ts から下記 export を逐語抽出(型連鎖が深く全文は持ち込まない)
// 抽出対象: WorktreeLineageOrigin, WorktreeLineageCaptureConfidence, WorktreeLineageCaptureSource, WorktreeLineageCapture, WorktreeLineage, WorktreeLineageWarningCode, WorktreeLineageWarning

export type WorktreeLineageOrigin = 'orchestration' | 'cli' | 'manual'

export type WorktreeLineageCaptureConfidence = 'explicit' | 'inferred'

export type WorktreeLineageCaptureSource =
  | 'explicit-cli-flag'
  | 'env-workspace'
  | 'cwd-context'
  | 'terminal-context'
  | 'orchestration-context'
  | 'active-workspace'
  | 'manual-action'

export type WorktreeLineageCapture = {
  source: WorktreeLineageCaptureSource
  confidence: WorktreeLineageCaptureConfidence
}

export type WorktreeLineage = {
  worktreeId: string
  worktreeInstanceId: string
  parentWorktreeId: string
  parentWorktreeInstanceId: string
  origin: WorktreeLineageOrigin
  capture: WorktreeLineageCapture
  orchestrationRunId?: string
  taskId?: string
  coordinatorHandle?: string
  createdByTerminalHandle?: string
  createdAt: number
}

export type WorktreeLineageWarningCode =
  | 'LINEAGE_PARENT_CONTEXT_MISSING'
  | 'LINEAGE_PARENT_CONTEXT_CONFLICT'
  | 'LINEAGE_PARENT_INSTANCE_STALE'

export type WorktreeLineageWarning = {
  code: WorktreeLineageWarningCode
  message: string
  details?: Record<string, unknown>
}
