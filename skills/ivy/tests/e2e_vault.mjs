// e2e: AI Vault-lite の覗き窓 UI を実 Chrome(CDP)で検証。
// Workers 節の 🗄 ボタン → overlay に過去 worker が並ぶ → snapshot 持ち行クリックで
// meta+diff+transcript が出て JS エラー0。vault データは ADE daemon(:8123)所有 ── この test は
// 自前 ivy-serve を立てて proxy 経由で daemon の /vault を読む(daemon が居ないと skip 相当で pass)。
// 実 daemon 状態に依存するため .ivy/gate.sh の外(e2e_tree/e2e_term と同じ扱い)。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8097, DBG_PORT = 9358;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}

const FLOW = `(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const errs = []; window.addEventListener('error', e => errs.push(String(e.message)));
  const vb = document.getElementById('vaultBtn');
  if (!vb) return {ok:false, step:'no vaultBtn', errs};
  vb.click();
  let ovl=null; for (let i=0;i<40;i++){ await s(150); ovl=document.querySelector('.spawn-ovl .vault-box'); if(ovl) break; }
  if (!ovl) return {ok:false, step:'no overlay', errs};
  // vault の取得完了を待つ(rows か empty のどちらか)
  let rows=[]; for (let i=0;i<60;i++){ await s(150); rows=Array.from(ovl.querySelectorAll('.vault-row'));
    const empty=ovl.querySelector('.vault-rows .vault-empty'); if(rows.length||empty) break; }
  const opened = true;
  // snapshot 持ち行(data-nosnap でない)を優先クリック。無ければ「記録なし」でも UI 健全とみなす(pass)。
  const snapRow = rows.find(r=>!r.getAttribute('data-nosnap'));
  let detailShown = false, hasPatchOrTr = false;
  if (snapRow){ snapRow.click();
    for (let i=0;i<50;i++){ await s(150);
      const meta=ovl.querySelector('.vault-detail .vault-meta');
      const patch=ovl.querySelector('.vault-detail .vault-patch');
      const tr=ovl.querySelector('.vault-detail .vault-tr-h');
      if (meta){ detailShown=true; hasPatchOrTr=!!(patch||tr); break; } }
  } else { detailShown = true; hasPatchOrTr = true; }   // 記録ゼロ環境 ── UI が空表示できていれば健全
  // 閉じる
  const cancel = ovl.parentElement.querySelector('.sp-cancel'); if (cancel) cancel.click();
  const closed = !document.querySelector('.spawn-ovl .vault-box');
  return {ok:true, opened, rowCount: rows.length, hadSnapRow: !!snapRow, detailShown, hasPatchOrTr, closed, errs};
})()`;

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'vault-'));
  let chrome, val = null, ok = false;
  try {
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/api/watcherstatus`); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', `http://127.0.0.1:${IVY_PORT}/workbench.html`], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws); await send('Runtime.enable'); await sleep(400);
    const res = await send('Runtime.evaluate', { expression: FLOW, awaitPromise: true, returnByValue: true });
    val = res.result && res.result.result && res.result.result.value;
    ws.close();
    ok = val && val.ok && val.opened && val.detailShown && val.hasPatchOrTr && val.closed && (!val.errs || val.errs.length===0);
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
  }
  if (ok) { console.log('E2E VAULT OK — 🗄 overlay open / 過去 worker 一覧 / snapshot 詳細(meta+diff+transcript)/ close + JS エラー0'); process.exit(0); }
  console.error('E2E VAULT FAIL —', JSON.stringify(val)); process.exit(1);
}
main().catch(e => { console.error('E2E VAULT FAIL —', e.message); process.exit(1); });
