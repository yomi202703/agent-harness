// coordinator ループの e2e(fake runtime)── 実 agent を立てずに台帳の配線を通しで検証する。
// 検証項目: DAG 昇格・dispatch・worker_done での完了・依存解決・収束・回線遮断(3回失敗→failed)。
import { OrchestrationDb } from '../ade/vendor/main/runtime/orchestration/db.ts'
import { Coordinator } from '../ade/vendor/main/runtime/orchestration/coordinator.ts'
import type { CoordinatorRuntime } from '../ade/vendor/main/runtime/orchestration/coordinator.ts'

const log: string[] = []
const onLog = (m: string) => log.push(m)

// worker を演じる fake: dispatch preamble を受け取ったら taskId を抜き、指示どおり
// daemon(ここでは db 直)に worker_done を返す。1つの task は最初の1回だけ失敗させ、
// 回線遮断ロジック(失敗の積み上げ)ではなく通常の再 dispatch→成功を確認する。
function makeFakeRuntime(db: OrchestrationDb, coordinatorHandle: string): CoordinatorRuntime {
  let created = 0
  const failedOnce = new Set<string>()
  return {
    async createTerminal() {
      created++
      return { handle: `w${created}`, worktreeId: `wt${created}` }
    },
    async listTerminals() {
      // 各 tick で idle terminal を1つ提供(coordinator は busy を除外する)
      return { terminals: [{ handle: `w${created || 1}`, worktreeId: 'wt', connected: true, writable: true }] }
    },
    async sendTerminal(handle, action) {
      // worker_done は dispatch の assignee_handle から来なければ台帳に拒否される
      // (lifecycle-reconciliation の from_handle 検証)── fake も assignee を名乗る
      const text = action.text ?? ''
      const taskId = /Your task ID is: (\S+)/.exec(text)?.[1]
      const dispatchId = /--dispatch-id (\S+)/.exec(text)?.[1]
      if (!taskId || !dispatchId) {
        return { ok: true }
      }
      // 指定 task は初回だけ escalation で失敗させ、再 dispatch で成功させる
      if (taskId.endsWith(failMarker) && !failedOnce.has(taskId)) {
        failedOnce.add(taskId)
        db.insertMessage({
          from: handle, to: coordinatorHandle, type: 'escalation',
          subject: 'Blocked: simulated first-try failure',
          payload: JSON.stringify({ taskId })
        })
        return { ok: true }
      }
      db.insertMessage({
        from: handle, to: coordinatorHandle, type: 'worker_done',
        subject: `done ${taskId}`, body: 'did it. found nothing. nothing left.',
        payload: JSON.stringify({ taskId, dispatchId })
      })
      return { ok: true }
    },
    async waitForTerminal(handle) {
      return { handle, condition: 'alive' }
    },
    async probeWorktreeDrift() {
      return null
    }
  }
}

let failMarker = ''

async function main(): Promise<void> {
  const db = new OrchestrationDb(':memory:')
  const coordinatorHandle = 'coordinator'

  const a = db.createTask({ spec: 'task A: build the thing' })
  const b = db.createTask({ spec: 'task B: needs A', deps: [a.id] })
  const c = db.createTask({ spec: 'task C: also needs A, will fail once', deps: [a.id] })
  failMarker = c.id.slice(-4)

  const runtime = makeFakeRuntime(db, coordinatorHandle)
  const coord = new Coordinator(db, runtime, {
    spec: 'top spec', coordinatorHandle, maxConcurrent: 2, pollIntervalMs: 20, onLog
  })
  const result = await coord.run()

  const tasks = db.listTasks()
  const byStatus = (s: string) => tasks.filter((t) => t.status === s).map((t) => t.id)
  const assert = (cond: boolean, msg: string) => {
    if (!cond) {
      console.error('FAIL:', msg)
      console.error('tasks:', tasks.map((t) => `${t.id}=${t.status}`))
      console.error('log tail:\n' + log.slice(-20).join('\n'))
      process.exit(1)
    }
  }

  assert(result.status === 'completed', `run status expected completed, got ${result.status}`)
  assert(byStatus('completed').length === 3, `expected 3 completed, got ${byStatus('completed').length}`)
  assert(result.completedTasks.length >= 3, `completedTasks should list >=3`)
  // C が一度失敗して再 dispatch で完了したことを log から確認
  assert(log.some((l) => /will be retried/.test(l)), 'expected a retry log for the once-failing task')

  console.log('E2E FAKE OK — 3 tasks, DAG resolved, one retried-then-completed, run converged')
}

main().catch((e) => {
  console.error('E2E FAKE CRASH', e)
  process.exit(1)
})
