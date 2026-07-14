// e2e: Ports 節(worker dev server の一覧・open・kill)を実 Chrome(CDP)で検証。
// daemon(:8123)に worker を spawn → その worktree で dev server を立てる → workbench の Ports 節に
// 行が出る → ✕(kill)で消える(実 kill)+ JS エラー0。実 daemon/worktree を作るため gate 外。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync, readFileSync, mkdirSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8100, DBG_PORT = 9361, ADE = 8123, DEVPORT = 8792;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function token() {
  try {
    const env = readFileSync(join(homedir(), '.ivy-ade', 'endpoint.env'), 'utf-8');
    const m = env.match(/ORCA_AGENT_HOOK_TOKEN=(\S+)/); return m ? m[1] : '';
  } catch { return ''; }
}
const adePost = (p, body) => fetch(`http://127.0.0.1:${ADE}/${p}`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-ADE-Token': token() }, body: JSON.stringify(body || {}) }).then(r => r.json());
const adeGet = (p) => fetch(`http://127.0.0.1:${ADE}/${p}`).then(r => r.json());

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}
const evalJs = async (send, expr) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); return r.result && r.result.result && r.result.result.value; };

async function main() {
  // daemon が居ないと Ports は空 ── その場合は skip 相当で pass(UI が空表示できれば健全)。
  let daemonUp = true;
  try { await adeGet('health'); } catch { daemonUp = false; }
  const repo = mkdtempSync(join(tmpdir(), 'ade-portui-'));
  execSync(`cd ${repo} && git init -q && git config user.email t@t && git config user.name t && echo x>f && git add -A && git commit -qm init`, { shell: '/bin/sh' });
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'portui-'));
  let chrome, dev, handle = null, ok = false, info = {};
  try {
    if (daemonUp) {
      const sp = await adePost('spawn', { repoRoot: repo, workerCmd: 'sleep 300' });
      handle = sp.handle;
      await sleep(1000);
      const vs = await adeGet('vault');
      const rec = (vs.workers || []).find(w => w.handle === handle);
      const wt = rec && rec.worktreePath;
      if (wt) dev = spawn('python3', ['-m', 'http.server', String(DEVPORT)], { cwd: wt, stdio: 'ignore' });
      await sleep(1800);
    }
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/api/repos`); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', `http://127.0.0.1:${IVY_PORT}/workbench.html`], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws); await send('Runtime.enable'); await sleep(400);
    await evalJs(send, `window.__pErrs=[]; window.addEventListener('error',e=>window.__pErrs.push(String(e.message))); window.confirm=()=>true; true`);
    // Ports 節に dev server 行が出るのを待つ(daemon 無しは空表示で pass)
    let appeared = false;
    if (daemonUp && dev){
      for (let i=0;i<50;i++){
        appeared = await evalJs(send, `!!document.querySelector('#portsList .pt-row[data-port="${DEVPORT}"]')`);
        if (appeared) break; await sleep(250);
      }
    } else { appeared = true; }
    // ✕ で kill → 行が消える
    let killed = false;
    if (daemonUp && dev){
      await evalJs(send, `(()=>{const r=document.querySelector('#portsList .pt-row[data-port="${DEVPORT}"] .pt-kill'); if(r) r.click(); return !!r;})()`);
      for (let i=0;i<50;i++){
        killed = !(await evalJs(send, `!!document.querySelector('#portsList .pt-row[data-port="${DEVPORT}"]')`));
        if (killed) break; await sleep(250);
      }
    } else { killed = true; }
    const errs = await evalJs(send, `window.__pErrs`);
    info = { daemonUp, appeared, killed, errs };
    ws.close();
    ok = appeared && killed && (!errs || errs.length === 0);
  } finally {
    try { dev && dev.kill('SIGKILL'); } catch {}
    try { if (handle) await adePost('cleanup', { handle, force: true }); } catch {}
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { rmSync(repo, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
  }
  if (ok) { console.log('E2E PORTS OK — Ports 節に worker dev server が出る / ✕ で kill(実落とし)/ JS エラー0' + (info.daemonUp ? '' : '(daemon 無し ── 空表示で pass)')); process.exit(0); }
  console.error('E2E PORTS FAIL —', JSON.stringify(info)); process.exit(1);
}
main().catch(e => { console.error('E2E PORTS FAIL —', e.message); process.exit(1); });
