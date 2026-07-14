// e2e: 左バー検索の Phase4 拡張(トグル case/word/regex + glob + 全置換)を実 Chrome(CDP)で検証。
// HOME 配下(SKILL 直下)に一意トークンを含む一時ファイルを作り、検索 UI で見つけ→置換ボタンで書換→
// fs で結果を確認して後始末する(実ファイル書換のため .ivy/gate.sh の外・e2e_tree と同じ扱い)。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8097, DBG_PORT = 9358;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const NEEDLE = 'IVYSEARCHTOK' + Date.now();
const REPL = 'IVYDONE' + Date.now();          // NEEDLE を含まない置換後(再検索で 0 件になる)
const FILE = join(SKILL, 'ivy_uitest_search_' + Date.now() + '.txt');

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}

const FLOW = (token, repl, skill) => `(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const errs = []; window.addEventListener('error', e => errs.push(String(e.message)));
  const $ = (id) => document.getElementById(id);
  for (let i=0;i<80 && !$('searchIn');i++) await s(150);
  const inp = $('searchIn'), res = $('searchResults'), sel = $('repoSelect');
  if (!inp || !res) return {ok:false, step:'no search UI'};
  // scope をこの repo(SKILL)に絞る ── HOME 全走査の遅さ/8s タイムアウトを避ける。
  if (sel){ for (let i=0;i<40 && !Array.from(sel.options).some(o=>o.value==='${skill}');i++) await s(150);
    sel.value='${skill}'; sel.dispatchEvent(new Event('change',{bubbles:true})); await s(400); }
  // 検索: トークンを打って Enter
  inp.value = '${token}'; inp.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
  let found=false; for (let i=0;i<50;i++){ await s(150); if (res.querySelector('.sr-hit')){found=true;break;} }
  // regex トグルを押すと再検索が走る(まだ一致するはず: トークンは英数字)
  $('tgRe').click(); await s(400);
  const reStillHits = !!res.querySelector('.sr-hit');
  $('tgRe').click(); await s(300);   // 戻す
  // 全置換: 置換後(NEEDLE を含まない)を入れて実行 → 再検索で 0 件になれば成功(confirm はスタブ)
  window.confirm = () => true;
  $('replaceIn').value = '${repl}';
  $('replaceBtn').click();
  let replaced=false; for (let i=0;i<60;i++){ await s(200); if (!res.querySelector('.sr-hit')){replaced=true;break;} }
  await s(300);
  return {ok:true, found, reStillHits, replaced, errs};
})()`;

async function main() {
  writeFileSync(FILE, NEEDLE + ' hello ' + NEEDLE + '\n');
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'search-'));
  let chrome, val = null, ok = false;
  try {
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/api/watcherstatus`); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', `http://127.0.0.1:${IVY_PORT}/workbench.html`], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws); await send('Runtime.enable'); await sleep(400);
    const r = await send('Runtime.evaluate', { expression: FLOW(NEEDLE, REPL, SKILL), awaitPromise: true, returnByValue: true });
    val = r.result && r.result.result && r.result.result.value;
    ws.close();
    const fileChanged = existsSync(FILE) && readFileSync(FILE, 'utf8').indexOf(REPL) >= 0;
    ok = val && val.ok && val.found && val.reStillHits && val.replaced && fileChanged && (!val.errs || val.errs.length===0);
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
    try { rmSync(FILE, { force: true }); } catch {}
  }
  if (ok) { console.log('E2E SEARCH OK — 全文検索 + regex トグル再検索 + 全置換(実ファイル書換)+ JS エラー0'); process.exit(0); }
  console.error('E2E SEARCH FAIL —', JSON.stringify(val)); process.exit(1);
}
main().catch(e => { console.error('E2E SEARCH FAIL —', e.message); process.exit(1); });
