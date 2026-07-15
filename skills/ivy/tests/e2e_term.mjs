// e2e: in-page xterm.js 端末を実ブラウザ(Chrome CDP)で開き、描画+WS+コマンド往復を検証する。
// puppeteer 不要 ── Chrome の remote-debugging(CDP)を node 組込 WebSocket で直接叩く(e2e_annotate と同型)。
// 実 PTY と実 WS を作るため .ivy/gate.sh の外(実サーバ依存の e2e と同じ扱い)。
// 使い方: node tests/e2e_term.mjs   ── 自前で ivy-serve を空きポートに立てて回し、後始末する。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8096;               // gate 外テスト専用(8090 live とも 8091- 帯とも重ねない)
const DBG_PORT = 9347;
const SESS = 'ivy-e2eterm';          // このテストが作る tmux session(後始末で kill)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  });
  return (method, params = {}, sessionId) => new Promise((resolve) => {
    const mid = ++id; pending.set(mid, resolve);
    const msg = { id: mid, method, params }; if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });
}

// ページ内で回す本体(実 DOM を駆動)。端末タブを開き、xterm 描画→WS open→echo 往復を確かめる。
const FLOW = `(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const errs = [];
  window.addEventListener('error', e => errs.push(String(e.message)));
  window.addEventListener('unhandledrejection', e => errs.push('rej:'+String(e.reason)));
  for (let i=0;i<80 && typeof window.ivyOpenTab!=='function';i++) await sleep(200);
  if (typeof window.ivyOpenTab!=='function') return {ok:false,step:'no ivyOpenTab'};
  // 先に Monaco(AMD loader = window.define/define.amd)を載せる ── md をソース表示/コードを開くと
  // 載る。これが居ると xterm UMD が AMD 経路に食われ「Terminal is not a constructor」で落ちた回帰の
  // 再現条件(owner 2026-07-14)。端末はこの後に開く。
  // loader は canonical な window.IvyMonaco を使う。
  try { if (window.IvyMonaco && window.IvyMonaco.ready) window.IvyMonaco.ready(); } catch(e){}
  for (let i=0;i<60 && !(window.define && window.define.amd);i++) await sleep(200);
  const amdPresent = !!(window.define && window.define.amd);
  window.ivyOpenTab({type:'term', name:'e2eterm', title:'e2e', key:'term:e2eterm'});
  let host=null;
  for (let i=0;i<60;i++){ host=document.querySelector('.tab-term .xterm'); if(host) break; await sleep(200); }
  if(!host) return {ok:false,step:'no .xterm rendered',errs};
  const handle = host.closest('.tab-term').parentElement._ivyTerm;
  if(!handle || !handle.term) return {ok:false,step:'no IvyTerm handle',errs};
  for(let i=0;i<50 && (!handle.ws || handle.ws.readyState!==1);i++) await sleep(100);
  const wsOpen = handle.ws && handle.ws.readyState===1;
  if(!wsOpen) return {ok:false,step:'ws not open',errs};
  await sleep(900);
  const readBuf = () => { const b=handle.term.buffer.active; let s='';
    for(let i=0;i<b.length;i++){ const ln=b.getLine(i); if(ln) s+=ln.translateToString(true)+'\\n'; } return s; };
  const promptNonEmpty = readBuf().replace(/\\s/g,'').length>0;
  handle.ws.send(new TextEncoder().encode('echo E2E_OK_$((3*3))\\n'));
  let out='';
  for(let i=0;i<40;i++){ await sleep(150); out=readBuf(); if(out.indexOf('E2E_OK_9')>=0) break; }
  return {ok:true, wsOpen, promptNonEmpty, roundTrip: out.indexOf('E2E_OK_9')>=0, amdPresent,
          canvasCount: document.querySelectorAll('.tab-term canvas').length,
          cols: handle.term.cols, rows: handle.term.rows, errs};
})()`;

function cleanupServer(server) {
  try { server && server.kill('SIGKILL'); } catch {}
  // 同期で確実に落とす ── tmux session は host-owned で WS 切断後も生きる(=移行の正しい挙動)ので
  // テストが作った SESS は明示 kill する。spawn 検出だと node 終了と競合して session が残る。
  try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; tmux kill-session -t =${SESS} 2>/dev/null; true`,
                 { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
}

async function main() {
  // 1) worktree の ivy-serve を空きポートに立てる(serve.sh は固定パスを exec するので直起動)
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)],
    { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'ivyterm-'));
  let chrome, ok = false, val = null;
  try {
    // server 起動待ち ── / が 200 = workbench を配れる(旧 /api/watcherstatus は gen=17 で退役)。
    // body は必ず読み捨てる: 放置すると undici が socket を掴んだままになり、下の cleanupServer の
    // `lsof -ti:PORT | xargs kill` が node 自身を巻き込んで SIGTERM(exit 143)で落ちる。
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/`); await r.arrayBuffer(); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`,
      `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check',
      `http://127.0.0.1:${IVY_PORT}/workbench.html`], { stdio: 'ignore' });
    let target;
    for (let i=0;i<40;i++){
      try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const list=await r.json();
        target=list.find(t=>t.type==='page'&&t.webSocketDebuggerUrl); if(target) break; } catch {}
      await sleep(250);
    }
    if (!target) throw new Error('no CDP target');
    const ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws);
    await send('Runtime.enable'); await sleep(400);
    const res = await send('Runtime.evaluate', { expression: FLOW, awaitPromise: true, returnByValue: true });
    if (process.env.E2E_DEBUG) console.error('RES:', JSON.stringify(res).slice(0, 800));
    // CDP: send() は message 全体を返す ── RemoteObject は res.result.result(値は .value)
    val = res.result && res.result.result && res.result.result.value;
    ws.close();
    ok = val && val.ok && val.wsOpen && val.roundTrip && val.promptNonEmpty
         && val.amdPresent            // Monaco の AMD loader 同居下で(= 回帰の再現条件)通ること
         && val.canvasCount >= 1 && (!val.errs || val.errs.length === 0);
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    cleanupServer(server);
  }
  if (ok) {
    console.log(`E2E TERM OK — AMD loader 同居下で xterm 描画 + WS open + echo 往復(E2E_OK_9)+ fit ${val.cols}x${val.rows} + canvas ${val.canvasCount} + JS エラー0`);
    process.exit(0);
  } else {
    console.error('E2E TERM FAIL —', JSON.stringify(val));
    process.exit(1);
  }
}
main().catch(e => { console.error('E2E TERM FAIL —', e.message); process.exit(1); });
