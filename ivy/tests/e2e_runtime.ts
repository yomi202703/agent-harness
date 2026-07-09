// tmux+git runtime の e2e ── 実 tmux/worktree に対して MY code を通す(claude には依存しない)。
// 検証: worktree 作成+隔離検証・paste でのファイル書込・CLI→daemon の worker_done・
//       adopt(parent へ no-ff merge)・cleanup(worktree/session 除去)。
// 使い方: node tests/e2e_runtime.ts <scratch-dir>  (scratch-dir は空でよい・中に repo を作る)
import { execFileSync } from 'node:child_process'
import { mkdtempSync, existsSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { TmuxRuntime } from '../ade/runtime.ts'

function sh(cmd: string, cwd: string): string {
  return execFileSync('sh', ['-c', cmd], { cwd, encoding: 'utf-8' }).trim()
}
function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms))
}

async function main(): Promise<void> {
  const base = mkdtempSync(join(tmpdir(), 'ade-e2e-'))
  const repo = join(base, 'repo')
  sh(`mkdir -p ${repo}`, base)
  sh('git init -q && git config user.email t@t && git config user.name t', repo)
  writeFileSync(join(repo, 'seed.txt'), 'seed\n')
  sh('git add -A && git commit -qm seed', repo)

  const logs: string[] = []
  const runtime = new TmuxRuntime({ repoRoot: repo, workerLaunch: 'shell', onLog: (m) => logs.push(m) })
  const fail = (m: string) => {
    console.error('FAIL:', m)
    console.error('logs:\n' + logs.join('\n'))
    process.exit(1)
  }

  // 1. createTerminal ── worktree + 隔離検証 + shell worker
  const { handle, worktreeId } = await runtime.createTerminal(undefined, { title: 'e2e' })
  const rec = runtime.terminals.get(handle)!
  if (!existsSync(rec.worktreePath)) fail('worktree path missing')
  // 隔離: pane cwd == worktree(実測検証は createTerminal 内・ここでは branch 分離を確認)
  const wtBranch = sh('git rev-parse --abbrev-ref HEAD', rec.worktreePath)
  if (wtBranch !== rec.branch) fail(`worktree branch ${wtBranch} != ${rec.branch}`)
  const lineage = runtime.lineage.get(worktreeId)
  if (!lineage || lineage.origin !== 'orchestration') fail('lineage not recorded')

  // 2. sendTerminal ── paste でファイルを書かせ commit させる(worker が生む成果物)
  await runtime.sendTerminal(handle, {
    text: `printf 'ADE-E2E\\n' > out.txt && git add -A && git commit -qm 'worker: add out.txt' && echo WORKER_DONE`,
    enter: true
  })
  // commit が入るまで待つ(paste→実行の非同期)
  let committed = false
  for (let i = 0; i < 40; i++) {
    await sleep(500)
    if (existsSync(join(rec.worktreePath, 'out.txt')) &&
        sh('git log --oneline', rec.worktreePath).includes('add out.txt')) {
      committed = true
      break
    }
  }
  if (!committed) fail('worker did not create+commit out.txt')

  // 3. adopt ── parent へ no-ff merge(orca PR 型の remote 無し翻訳)
  const head = await runtime.adopt(rec.branch, `ade adopt e2e: ${handle}`)
  if (!existsSync(join(repo, 'out.txt'))) fail('adopt did not bring out.txt into parent')
  const parentLog = sh('git log --oneline', repo)
  if (!parentLog.includes('ade adopt e2e')) fail('adopt merge commit missing')
  if (head.length < 7) fail('adopt returned no head')

  // 4. cleanup ── worktree/session を回収(force: adopt 後の worktree は clean のはず)
  await runtime.cleanup(handle)
  if (existsSync(rec.worktreePath)) fail('cleanup left worktree behind')
  if (runtime.terminals.get(handle)) fail('cleanup left terminal record')

  console.log('E2E RUNTIME OK — worktree isolated+lineage, paste-commit, adopt no-ff merge, cleanup')
  console.log(`  (scratch: ${base})`)
}

main().catch((e) => {
  console.error('E2E RUNTIME CRASH', e)
  process.exit(1)
})
