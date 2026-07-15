// 系譜(WorktreeLineage・orca の型を逐語使用)と terminal 台帳の永続化。
// orca は orca-data.json の persistence store に持つ ── ここでは同じ「JSON file が真実」
// 方式を最小で写す。daemon 単一プロセスが唯一の writer なので排他は不要。
import { readFileSync, writeFileSync, renameSync, existsSync } from 'node:fs'
import type { WorktreeLineage } from './vendor/shared/worktree-lineage-types.ts'
import { LINEAGE_PATH, TERMINALS_PATH, ensureAdeHome } from './paths.ts'

function loadJson<T>(path: string, fallback: T): T {
  if (!existsSync(path)) {
    return fallback
  }
  try {
    return JSON.parse(readFileSync(path, 'utf-8')) as T
  } catch {
    return fallback
  }
}

// Why: rename による原子的書き込み ── daemon が殺されても半端な JSON を残さない
function saveJson(path: string, value: unknown): void {
  ensureAdeHome()
  const tmp = path + '.tmp'
  writeFileSync(tmp, JSON.stringify(value, null, 2))
  renameSync(tmp, path)
}

// ── 系譜 ──

export class LineageStore {
  private map: Record<string, WorktreeLineage>

  constructor() {
    this.map = loadJson(LINEAGE_PATH, {})
  }

  get(worktreeId: string): WorktreeLineage | undefined {
    return this.map[worktreeId]
  }

  all(): Record<string, WorktreeLineage> {
    return { ...this.map }
  }

  set(worktreeId: string, lineage: WorktreeLineage): WorktreeLineage {
    this.map[worktreeId] = lineage
    saveJson(LINEAGE_PATH, this.map)
    return lineage
  }

  remove(worktreeId: string): void {
    delete this.map[worktreeId]
    saveJson(LINEAGE_PATH, this.map)
  }
}

// ── terminal 台帳 ──
// orca では terminal は runtime が持つ揮発 + persistence の複合。ここでは
// 「handle → tmux session / worktree の対応」だけを永続化する(daemon 再起動や
// session 復活越しに worktree との対応を失わないため ── 2026-07-08 の隔離喪失の教訓)。

export type TerminalRecord = {
  handle: string
  tmuxSession: string
  repoRoot: string
  worktreePath: string
  branch: string
  createdAt: number
  title: string | null
  // 所有 main の tag(並列 main の起床フィルタ用・2026-07-10)。旧 record は欠落 = unowned。
  owner?: string | null
}

export class TerminalStore {
  private map: Record<string, TerminalRecord>

  constructor() {
    this.map = loadJson(TERMINALS_PATH, {})
  }

  get(handle: string): TerminalRecord | undefined {
    return this.map[handle]
  }

  all(): TerminalRecord[] {
    return Object.values(this.map)
  }

  byRepo(repoRoot: string): TerminalRecord[] {
    return this.all().filter((t) => t.repoRoot === repoRoot)
  }

  byWorktreePath(path: string): TerminalRecord | undefined {
    return this.all().find((t) => t.worktreePath === path)
  }

  set(rec: TerminalRecord): TerminalRecord {
    this.map[rec.handle] = rec
    saveJson(TERMINALS_PATH, this.map)
    return rec
  }

  remove(handle: string): void {
    delete this.map[handle]
    saveJson(TERMINALS_PATH, this.map)
  }

  nextHandle(): string {
    let n = 1
    while (this.map[`w${n}`]) {
      n++
    }
    return `w${n}`
  }
}
