// e2e: file watcher(/api/treeevents SSE + Files ツリーのライブ反映)を実 Chrome(CDP)で検証。
// tree の root dir を読み、そこへ Node fs で外部からファイルを作る → UI 操作ゼロで tree に現れることを見る。
// 実ファイルを HOME 配下(tree root = ivy skill or HOME)に一時作成するため .ivy/gate.sh の外。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, unlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8099, DBG_PORT = 9360;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}
const evalJs = async (send, expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  return r.result && r.result.result && r.result.result.value;
};

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'watch-'));
  let chrome, ok = false, info = {};
  let markerPath = null;
  try {
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/api/repos`); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', `http://127.0.0.1:${IVY_PORT}/workbench.html`], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws); await send('Runtime.enable'); await sleep(400);
    // 1) tree root を得る(先頭 tree-row の親ディレクトリ)。エラー監視も仕込む。
    await evalJs(send, `window.__watchErrs=[]; window.addEventListener('error',e=>window.__watchErrs.push(String(e.message))); true`);
    let root = null;
    for (let i=0;i<60;i++){
      root = await evalJs(send, `(()=>{const r=document.querySelector('#filesTree .tree-row[data-path]');return r?r.dataset.path:null;})()`);
      if (root) break; await sleep(200);
    }
    if (!root) throw new Error('no tree rows');
    const rootDir = dirname(root);
    info.rootDir = rootDir;
    // 2) 外部(Node fs)からファイルを作る ── UI は一切触らない
    const marker = 'ivy_watch_' + Date.now() + '.txt';
    markerPath = join(rootDir, marker);
    await sleep(1200);                          // root watch(SSE)が張られる猶予
    writeFileSync(markerPath, 'external-change');
    // 3) UI 操作ゼロで marker 行が tree に現れるのを待つ(最大 ~9s)
    let appeared = false;
    for (let i=0;i<60;i++){
      appeared = await evalJs(send, `!!document.querySelector('#filesTree .tree-row[data-path=${JSON.stringify(markerPath)}]')`);
      if (appeared) break; await sleep(200);
    }
    // 4) 外部削除 → UI から消えるのも確認
    let gone = false;
    if (appeared){
      unlinkSync(markerPath); markerPath = null;
      for (let i=0;i<60;i++){
        gone = !(await evalJs(send, `!!document.querySelector('#filesTree .tree-row[data-path=${JSON.stringify(join(rootDir, marker))}]')`));
        if (gone) break; await sleep(200);
      }
    }
    const errs = await evalJs(send, `window.__watchErrs`);
    info = { ...info, appeared, gone, errs };
    ws.close();
    ok = appeared && gone && (!errs || errs.length === 0);
  } finally {
    try { if (markerPath) unlinkSync(markerPath); } catch {}
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
  }
  if (ok) { console.log('E2E WATCH OK — 外部ファイル作成/削除が UI 操作ゼロで Files ツリーに反映(SSE live)+ JS エラー0'); process.exit(0); }
  console.error('E2E WATCH FAIL —', JSON.stringify(info)); process.exit(1);
}
main().catch(e => { console.error('E2E WATCH FAIL —', e.message); process.exit(1); });
