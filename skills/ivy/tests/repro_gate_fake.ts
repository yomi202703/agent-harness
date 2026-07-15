// scripts/repro_gate.sh(bug-hunt の PoC オラクル gate)を実 git repo + worktree で検証する。
// 3判定を実射: fix-confirmed(base 再現→HEAD 解消)・repro-only(base 再現・HEAD 未修正)・
// not-reproduced(未改変 base で再現しない=自作/幻覚 → fail)。tmux/claude には依存しない軽量 e2e。
// さらに error/guard の3分岐も実射: 引数不足の usage(exit 64)・poc_path 不在の GATE error(exit 2)・
// base_ref 未解決の GATE error(exit 2)── 出力と exit code の両方を分岐ごとに assert する。
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const gate = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'scripts', 'repro_gate.sh')
const assert = (cond: boolean, msg: string) => { if (!cond) { console.error('FAIL:', msg); process.exit(1) } }

// bug 入り source(last() が末尾でなく範囲外 index を返す)と、それを検知する PoC。node のみで完結。
const BUGGY = 'export function last(xs){ return xs[xs.length]; }\n'
const FIXED = 'export function last(xs){ return xs[xs.length-1]; }\n'
const POC = "import { last } from './app.mjs'\nprocess.exit(last([1,2,3]) === 3 ? 0 : 1)\n"
const POC_FAKE = 'process.exit(0)\n' // バグと無関係に常に0 ── 未改変 base で「再現しない」

const git = (cwd: string, ...args: string[]) => {
  const r = spawnSync('git', args, { cwd, encoding: 'utf8' })
  assert(r.status === 0, `git ${args.join(' ')} failed: ${r.stderr}`)
  return r.stdout.trim()
}

const root = mkdtempSync(path.join(tmpdir(), 'repro-gate-'))
const repo = path.join(root, 'proj')
try {
  mkdirSync(repo)
  git(repo, 'init', '-q')
  git(repo, 'config', 'user.email', 't@t'); git(repo, 'config', 'user.name', 't')
  writeFileSync(path.join(repo, 'app.mjs'), BUGGY)
  git(repo, 'add', '-A'); git(repo, 'commit', '-qm', 'base')
  const base = git(repo, 'rev-parse', 'HEAD')

  const mkWt = (name: string) => {
    const d = path.join(root, name)
    git(repo, 'worktree', 'add', '-q', '-b', `worker/${name}`, d, 'HEAD')
    git(d, 'config', `branch.worker/${name}.base`, base) // harness が worktree 生成時に焼く base
    return d
  }
  const run = (wt: string) => spawnSync('sh', [gate, wt, 'poc.mjs', 'node poc.mjs'], { encoding: 'utf8' })

  // 1. fix-confirmed: PoC + 修正
  const w1 = mkWt('fixed')
  writeFileSync(path.join(w1, 'poc.mjs'), POC); writeFileSync(path.join(w1, 'app.mjs'), FIXED)
  git(w1, 'add', '-A'); git(w1, 'commit', '-qm', 'fix+poc')
  const r1 = run(w1)
  assert(r1.status === 0 && /fix-confirmed/.test(r1.stdout), `expected fix-confirmed pass, got status=${r1.status} out=${r1.stdout}`)

  // 2. repro-only: PoC のみ・未修正
  const w2 = mkWt('reproonly')
  writeFileSync(path.join(w2, 'poc.mjs'), POC)
  git(w2, 'add', '-A'); git(w2, 'commit', '-qm', 'poc')
  const r2 = run(w2)
  assert(r2.status === 0 && /repro-only/.test(r2.stdout), `expected repro-only pass, got status=${r2.status} out=${r2.stdout}`)

  // 3. not-reproduced: base で再現しない PoC → fail(自作/幻覚を弾く核心)
  const w3 = mkWt('halluc')
  writeFileSync(path.join(w3, 'poc.mjs'), POC_FAKE)
  git(w3, 'add', '-A'); git(w3, 'commit', '-qm', 'fake')
  const r3 = run(w3)
  assert(r3.status === 1 && /not-reproduced/.test(r3.stdout), `expected not-reproduced fail, got status=${r3.status} out=${r3.stdout}`)

  // 4. usage エラー: 引数不足(run_cmd 欠落)→ stderr に usage 文言・exit 64
  const r4 = spawnSync('sh', [gate, repo, 'poc.mjs'], { encoding: 'utf8' })
  assert(r4.status === 64 && /usage: sh scripts\/repro_gate\.sh/.test(r4.stderr),
    `expected usage error exit 64, got status=${r4.status} err=${r4.stderr}`)

  // 5. poc_path 不在: worktree はあるが poc ファイルが無い → GATE error(poc_path 不在)・exit 2
  const w5 = mkWt('nopoc') // poc.mjs を書かない
  const r5 = run(w5)
  assert(r5.status === 2 && /GATE: error \(poc_path 不在: poc\.mjs\)/.test(r5.stdout),
    `expected poc_path 不在 error exit 2, got status=${r5.status} out=${r5.stdout}`)

  // 6. base_ref 未解決: poc はあるが branch.<b>.base 未設定 かつ 第4引数なし → GATE error(base_ref 未解決)・exit 2
  const w6 = path.join(root, 'nobase')
  git(repo, 'worktree', 'add', '-q', '-b', 'worker/nobase', w6, 'HEAD') // mkWt と違い base config を焼かない
  writeFileSync(path.join(w6, 'poc.mjs'), POC) // poc_path 存在チェック(step 5 の分岐)を通す
  const r6 = run(w6)
  assert(r6.status === 2 && /GATE: error \(base_ref 未解決/.test(r6.stdout),
    `expected base_ref 未解決 error exit 2, got status=${r6.status} out=${r6.stdout}`)

  console.log('REPRO GATE FAKE OK — fix-confirmed pass, repro-only pass, not-reproduced blocked, usage/poc-missing/base-unresolved errors caught')
} finally {
  try { rmSync(root, { recursive: true, force: true }) } catch {}
}
