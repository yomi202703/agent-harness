// scripts/mutate_gate.sh(test-forge の変異オラクル gate)を実ファイルで検証する。
// 4判定を実射: oracle-strong(未変異 pass・変異体を kill)・vacuous(未変異 pass だが1つも殺せない=空虚)・
// fails-on-correct(未変異でテストが落ちる=壊れたテスト)・error(変異点ゼロ)。tmux/claude/git に依存しない軽量 e2e。
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const gate = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'scripts', 'mutate_gate.sh')
const assert = (cond: boolean, msg: string) => { if (!cond) { console.error('FAIL:', msg); process.exit(1) } }

// 変異対象(cmp は a<b を返す ── 唯一の変異点 '<')。node のみで完結。
const TARGET = 'export function cmp(a,b){ return a < b; }\n'
// 挙動を検証する本物のテスト: 変異(<→>)で cmp(1,2) が false になり落ちる → 殺される
const TEST_STRONG = "import { cmp } from './cmp.mjs'\nprocess.exit(cmp(1,2)===true && cmp(2,1)===false ? 0 : 1)\n"
// 空虚テスト: 型だけ見る ── 変異しても cmp は関数のまま → 生存(何も検証していない)
const TEST_VACUOUS = "import { cmp } from './cmp.mjs'\nprocess.exit(typeof cmp === 'function' ? 0 : 1)\n"
// 壊れたテスト: 正しい source で既に落ちる(cmp(1,2) は true なのに false を期待)
const TEST_BROKEN = "import { cmp } from './cmp.mjs'\nprocess.exit(cmp(1,2)===false ? 0 : 1)\n"
// 変異点ゼロの対象(演算子が無い)+ それでも clean は pass するテスト(error 判定は clean pass の後段)
const TARGET_NOOP = 'export function answer(){ return 42; }\n'
const TEST_NOOP = "import { answer } from './cmp.mjs'\nprocess.exit(typeof answer === 'function' ? 0 : 1)\n"

const root = mkdtempSync(path.join(tmpdir(), 'mutate-gate-'))
const mkCase = (name: string, target: string, test: string) => {
  const d = path.join(root, name); mkdirSync(d)
  writeFileSync(path.join(d, 'cmp.mjs'), target)
  writeFileSync(path.join(d, 'test.mjs'), test)
  return spawnSync('sh', [gate, d, 'cmp.mjs', 'node test.mjs'], { encoding: 'utf8' })
}
try {
  const r1 = mkCase('strong', TARGET, TEST_STRONG)
  assert(r1.status === 0 && /oracle-strong/.test(r1.stdout), `expected oracle-strong pass, got status=${r1.status} out=${r1.stdout}`)

  const r2 = mkCase('vacuous', TARGET, TEST_VACUOUS)
  assert(r2.status === 1 && /vacuous/.test(r2.stdout), `expected vacuous fail, got status=${r2.status} out=${r2.stdout}`)

  const r3 = mkCase('broken', TARGET, TEST_BROKEN)
  assert(r3.status === 1 && /fails-on-correct/.test(r3.stdout), `expected fails-on-correct fail, got status=${r3.status} out=${r3.stdout}`)

  const r4 = mkCase('noop', TARGET_NOOP, TEST_NOOP)
  assert(r4.status === 2 && /変異点ゼロ/.test(r4.stdout), `expected error (no mutants), got status=${r4.status} out=${r4.stdout}`)

  console.log('MUTATE GATE FAKE OK — oracle-strong pass, vacuous blocked, fails-on-correct blocked, no-mutants error')
} finally {
  try { rmSync(root, { recursive: true, force: true }) } catch {}
}
