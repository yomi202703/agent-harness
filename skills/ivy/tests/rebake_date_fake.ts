// scripts/rebake.py 步3(日付)を実 rebake で検証する e2e(fake fixture)。
// 芯: 日付は「実際にデータを読み直した時だけ」進む。データを読む step は 1(逐語 .pr[data-src])と
// 2(data-hash-src の連結読み)だけ ── 両方空振りの view で日付が繰り上がると、view は裏付けの無い
// 鮮度を owner に主張する(bugs/2026-07-16_rebake-date-advances-without-reread.md)。
// 検証: 逐語0+hash-src無=据え置き / 逐語あり=今日へ / hash-src あり=今日へ。据え置きは stdout で報せる。
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const rebake = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'scripts', 'rebake.py')
const assert = (cond: boolean, msg: string) => { if (!cond) { console.error('FAIL:', msg); process.exit(1) } }

const today = new Date().toLocaleDateString('en-CA')  // ローカル暦の YYYY-MM-DD(python の date.today() と同じ日)
const STALE = '2026-07-09'
assert(STALE !== today, 'fixture の据え置き日付が今日と衝突している ── STALE を過去日に')

// repo ルート = view を含む .ivy の親(rebake の規約)。fixture ごとに独立 repo を作る。
function bake(bodyHtml: string, files: Record<string, string> = {}) {
  const base = mkdtempSync(path.join(tmpdir(), 'ivy-date-'))
  const iv = path.join(base, '.ivy')
  mkdirSync(iv)
  for (const [rel, body] of Object.entries(files)) writeFileSync(path.join(base, rel), body)
  const view = path.join(iv, 'v.html')
  writeFileSync(view, `<!doctype html><html><body><main>${bodyHtml}` +
    `<div class="stamp">${STALE} 時点</div></main></body></html>`)
  const r = spawnSync('python3', [rebake, view], { encoding: 'utf8' })
  return { code: r.status, out: r.stdout || '', err: r.stderr || '', html: readFileSync(view, 'utf8') }
}

// 1. 逐語0ブロック + data-hash-src 無し ── データを1バイトも読み直していないので日付は据え置き
let r = bake('<p>散文だけ</p>')
assert(r.code === 0, `素の view は通過すべき (code=${r.code}, err=${r.err})`)
assert(r.html.includes(`${STALE} 時点`),
  `逐語0+hash-src無では日付を据え置くべき (html に ${STALE} が無い)`)
assert(!r.html.includes(`${today} 時点`),
  `逐語0+hash-src無で今日へ繰り上げてはいけない (html=${r.html})`)
// no silent caps ── 据え置いた事実を報せないと「古い日付が残っている」と誤読される
assert(/据え置き/.test(r.out), `据え置きは stdout で報せるべき (out=${r.out})`)

// 2. 逐語ブロックあり(步1 が実データを読む)── 日付は今日へ進む
r = bake('<div class="pr" data-src="src.txt"><pre>ふるい</pre></div>', { 'src.txt': 'あたらしい\n' })
assert(r.code === 0, `逐語 view は通過すべき (code=${r.code}, err=${r.err})`)
assert(r.html.includes('あたらしい'), `步1 が逐語を焼き直しているはず (html=${r.html})`)
assert(r.html.includes(`${today} 時点`),
  `逐語を読み直したら日付は今日へ進むべき (html に ${today} が無い)`)
assert(!r.html.includes(`${STALE} 時点`), `古い日付が残ってはいけない (html=${r.html})`)

// 3. 逐語0だが data-hash-src あり(步2 が実データを読む)── 日付は今日へ進む
r = bake('<span class="rev">000000000000</span><span data-hash-src="src.txt">x</span>',
  { 'src.txt': 'data\n' })
assert(r.code === 0, `hash-src view は通過すべき (code=${r.code}, err=${r.err})`)
assert(r.html.includes(`${today} 時点`),
  `hash-src を読み直したら日付は今日へ進むべき (html に ${today} が無い / out=${r.out})`)

console.log('rebake_date_fake: OK (日付は再読時のみ前進・据え置きは 3 ケース)')
