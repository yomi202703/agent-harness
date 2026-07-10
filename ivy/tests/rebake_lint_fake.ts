// scripts/rebake.py 步6(様式 lint = 検証層)を実 rebake で検証する e2e(fake fixture)。
// templates/view-rules.json の禁則 registry を実際に読ませ、fixture view を焼いて exit/出力を実射する。
// 検証: clean=通過 / font-size 9px=error(exit1) / literal color=warn(exit0+注意) / 旧様式(data-style無)=素通り。
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const rebake = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'scripts', 'rebake.py')
const assert = (cond: boolean, msg: string) => { if (!cond) { console.error('FAIL:', msg); process.exit(1) } }

// repo ルート = view を含む .ivy の親(rebake の規約)。fixture ごとに独立 repo を作る。
function bake(pageCss: string, opts: { style?: string } = {}) {
  const style = opts.style ?? 'editorial'
  const base = mkdtempSync(path.join(tmpdir(), 'ivy-lint-'))
  const iv = path.join(base, '.ivy')
  mkdirSync(iv)
  const view = path.join(iv, 'v.html')
  const mainAttr = style === '' ? '' : ` data-style="${style}"`
  // canonical マーカーは置かない ── rebake は canonical が読める時だけ焼き込む。マーカー無しの
  // 素の <style> を page CSS として lint 対象にする(canonical 除外の regex は素通り)。
  writeFileSync(view, `<!doctype html><html><head><style>${pageCss}</style></head>` +
    `<body><main${mainAttr}>x</main></body></html>`)
  const r = spawnSync('python3', [rebake, view], { encoding: 'utf8' })
  return { code: r.status, out: r.stdout || '', err: r.stderr || '' }
}

// 1. clean な page CSS(token 経由・床上の font-size)── 通過
let r = bake('.x{font-size:13px;color:var(--muted);background:var(--panel)}')
assert(r.code === 0, `clean view は通過すべき (code=${r.code}, err=${r.err})`)

// 2. font-size 9px ── FONT_SIZE_FLOOR error で exit1
r = bake('.x{font-size:9px}')
assert(r.code !== 0, 'font-size 9px は exit1 すべき')
assert(/FONT_SIZE_FLOOR/.test(r.err), `error は id 付きで報せるべき (err=${r.err})`)

// 3. リテラル色(background:#fff)── COLOR_NO_LITERAL warn: exit0 だが注意を出す
r = bake('.x{background:#fff}')
assert(r.code === 0, `warn は焼きを止めない (code=${r.code}, err=${r.err})`)
assert(/COLOR_NO_LITERAL/.test(r.out), `warn は id 付きで注意すべき (out=${r.out})`)

// 3b. リテラル色でも var()・box-shadow は誤検知しない
r = bake('.x{background:var(--panel);box-shadow:0 1px 2px rgba(0,0,0,.1);border:1px solid var(--line)}')
assert(r.code === 0 && !/COLOR_NO_LITERAL/.test(r.out), `var/box-shadow は誤検知しない (out=${r.out})`)

// 4. 旧様式(data-style 宣言なし)── lint 自体を回さず素通り
r = bake('.x{font-size:9px;background:#fff}', { style: '' })
assert(r.code === 0, `旧様式 view は lint を回さず通過すべき (code=${r.code}, err=${r.err})`)

console.log('rebake_lint_fake: OK (registry-driven 検証層 4+1 ケース)')
