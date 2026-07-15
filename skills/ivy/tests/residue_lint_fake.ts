// テストが残骸を残す2つの字面を静的に落とす lint(実サーバ非依存 ── gate 内)。
//   使い方: `node tests/residue_lint_fake.ts`。exit 0 = pass。
//
// 由来 = bugs/2026-07-15_test-residue-in-home.md。e2e_ivyignore が HOME 直下に使い捨て root を撒き、
// 6個溜めていた。欠陥は独立に2つ積んでいた ── 置き場所(だから「見える」)と後始末(だから「残る」)。
// どちらも字面で捕まるので CLAUDE.md の散文ではなく gate に置く(decisions 2026-07-15)。
//
// 検出する2つ:
//   EXIT_SKIPS_CLEANUP    ── finally を持つ try の中の process.exit。Node は exit でスタックを
//                            巻き戻さないので finally は走らない。後始末を書いても黙って飛ぶ。
//                            house idiom = exit を try/finally の外へ出す(annotate/term/tree/watch)。
//   TEMPROOT_AT_HOME_ROOT ── mkdtempSync を HOME 直下に作る。ivy-serve の under_home() が要求するのは
//                            「HOME 配下」であって「HOME 直下」ではない ── 部分ディレクトリで足りる。
//                            HOME 直下は人のツリーの根に出るので、漏れた瞬間に owner の面を汚す。
//
// この lint 自体が発火することを fixture で先に射す ── 黙って通る detector は無い方がマシ。
import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))

// ── 字面の除去 ──────────────────────────────────────────────────────────────
// コメント/文字列/テンプレートの中身を空白へ潰す(長さと改行は保つので行番号がずれない)。
// テンプレートは中身ごと潰す ── `${...}` の波括弧は対で消えるので括弧勘定は保たれ、
// ブラウザへ流し込む JS 文字列の中の process.exit を実コードと取り違えない。
function blank(src: string): string {
  const out = src.split('')
  let i = 0, state: string | null = null
  while (i < src.length) {
    const c = src[i], c2 = src[i + 1]
    if (!state) {
      if (c === '/' && c2 === '/') { state = 'line'; out[i] = out[i + 1] = ' '; i += 2; continue }
      if (c === '/' && c2 === '*') { state = 'block'; out[i] = out[i + 1] = ' '; i += 2; continue }
      if (c === "'" || c === '"' || c === '`') { state = c; i++; continue }
      i++; continue
    }
    if (state === 'line') { if (c === '\n') state = null; else out[i] = ' '; i++; continue }
    if (state === 'block') {
      if (c === '*' && c2 === '/') { out[i] = out[i + 1] = ' '; state = null; i += 2; continue }
      if (c !== '\n') out[i] = ' '
      i++; continue
    }
    if (c === '\\') { out[i] = ' '; if (i + 1 < src.length && src[i + 1] !== '\n') out[i + 1] = ' '; i += 2; continue }
    if (c === state) { state = null; i++; continue }
    if (c !== '\n') out[i] = ' '
    i++
  }
  return out.join('')
}

const matchBrace = (s: string, open: number): number => {
  let d = 0
  for (let i = open; i < s.length; i++) {
    if (s[i] === '{') d++
    else if (s[i] === '}' && --d === 0) return i
  }
  return -1
}

// try の閉じ括弧の後ろに(任意の catch を跨いで)finally が続くか。
function hasFinally(s: string, close: number): boolean {
  let i = close + 1
  const ws = () => { while (i < s.length && /\s/.test(s[i])) i++ }
  ws()
  if (s.startsWith('catch', i)) {
    i += 5; ws()
    if (s[i] === '(') { let d = 0; for (; i < s.length; i++) { if (s[i] === '(') d++; else if (s[i] === ')' && --d === 0) { i++; break } } }
    ws()
    if (s[i] === '{') { const e = matchBrace(s, i); if (e < 0) return false; i = e + 1 }
    ws()
  }
  return s.startsWith('finally', i)
}

type Finding = { id: string; line: number }
const lineOf = (s: string, idx: number) => s.slice(0, idx).split('\n').length

export function scan(src: string): Finding[] {
  const s = blank(src)
  const found: Finding[] = []
  // 1. finally を持つ try の中の process.exit
  for (const m of s.matchAll(/\btry\s*\{/g)) {
    const open = m.index! + m[0].length - 1
    const close = matchBrace(s, open)
    if (close < 0 || !hasFinally(s, close)) continue
    for (const e of s.slice(open, close).matchAll(/\bprocess\s*\.\s*exit\s*\(/g)) {
      found.push({ id: 'EXIT_SKIPS_CLEANUP', line: lineOf(s, open + e.index!) })
    }
  }
  // 2. HOME 直下の使い捨て root(join の引数が homedir() の後ろ1つだけ = 根に置いている)
  for (const m of s.matchAll(/mkdtempSync\s*\(\s*join\s*\(\s*homedir\s*\(\s*\)\s*,([^)]*)\)/g)) {
    if (!m[1].includes(',')) found.push({ id: 'TEMPROOT_AT_HOME_ROOT', line: lineOf(s, m.index!) })
  }
  for (const m of s.matchAll(/mkdtempSync\s*\(\s*homedir\s*\(\s*\)\s*\+/g)) {
    found.push({ id: 'TEMPROOT_AT_HOME_ROOT', line: lineOf(s, m.index!) })
  }
  return found.sort((a, b) => a.line - b.line)
}

// ── 步1: detector が実際に発火するかを fixture で射る ────────────────────────
let bad = 0
const ids = (src: string) => scan(src).map((f) => f.id).join(',')
const t = (name: string, src: string, want: string) => {
  const got = ids(src)
  if (got !== want) { console.error(`FAIL: ${name} ── want "${want}", got "${got}"`); bad++ }
}

t('exit inside try+finally', `try { process.exit(0) } finally { rmSync(d) }`, 'EXIT_SKIPS_CLEANUP')
t('exit inside try+catch+finally', `try { process.exit(0) } catch (e) { log(e) } finally { rmSync(d) }`, 'EXIT_SKIPS_CLEANUP')
t('exit after try/finally (house idiom)', `try { ok = run() } finally { rmSync(d) }\nprocess.exit(ok ? 0 : 1)`, '')
t('exit inside try+catch, no finally', `try { process.exit(0) } catch (e) { log(e) }`, '')
t('nested try, outer has finally', `try { try { process.exit(1) } catch {} } finally { rmSync(d) }`, 'EXIT_SKIPS_CLEANUP')
t('exit in a template literal is not our code', 'const F = `try { process.exit(9) } finally { x() }`\ntry { r() } finally { rmSync(d) }', '')
t('exit in a comment', `try { r() /* process.exit(0) */ } finally { rmSync(d) }`, '')
t('exit in a string', `try { log('process.exit(0)') } finally { rmSync(d) }`, '')
t('temp root at HOME root', `const R = mkdtempSync(join(homedir(), '.ivy-igtest-'))`, 'TEMPROOT_AT_HOME_ROOT')
t('temp root under HOME subdir', `const R = mkdtempSync(join(homedir(), '.cache', 'ivy-igtest-'))`, '')
t('temp root in tmpdir', `const R = mkdtempSync(join(tmpdir(), 'ivy-e2e-'))`, '')
t('temp root by concat at HOME root', `const R = mkdtempSync(homedir() + '/.ivy-igtest-')`, 'TEMPROOT_AT_HOME_ROOT')
t('both defects stacked', `const R = mkdtempSync(join(homedir(), '.x-'))\ntry { process.exit(0) } finally { rmSync(R) }`,
  'TEMPROOT_AT_HOME_ROOT,EXIT_SKIPS_CLEANUP')

if (bad) { console.error(`residue_lint_fake: detector 自己射で ${bad} 件 FAIL`); process.exit(1) }

// ── 步2: 実 corpus に当てる ─────────────────────────────────────────────────
const corpus = readdirSync(HERE).filter((f) => /\.(mjs|ts)$/.test(f)).sort()
const hits: string[] = []
for (const f of corpus) {
  for (const v of scan(readFileSync(path.join(HERE, f), 'utf8'))) hits.push(`tests/${f}:${v.line} ${v.id}`)
}
if (hits.length) {
  console.error('residue_lint_fake: FAIL ── テストが残骸を残す字面:')
  for (const h of hits) console.error('  ' + h)
  console.error('  EXIT_SKIPS_CLEANUP    → exit を try/finally の外へ出す(e2e_tree.mjs の形)')
  console.error('  TEMPROOT_AT_HOME_ROOT → 使い捨て root は tmpdir() か HOME の部分ディレクトリへ')
  process.exit(1)
}
console.log(`residue_lint_fake: OK (detector 自己射 13 ケース + corpus ${corpus.length} ファイル clean)`)
