// e2e: /api/savefile の保存往復と「ディスク上で変わっている(agent が触った?)」注記(workbench.html:1167)を
// 実 Chrome(CDP・headless)で検証。owner 報告「md 編集中に『エージェントがいじった?』が出た。agent は
// 触っていない ── バグ?」の切り分け台帳(T7)。
//
// 判定する3つ:
//  (a) 自己保存だけで偽注記が出ないか(自己エコー bug の有無)── 保存→再保存が 200/「保存した」で通る。
//  (b) 外部プロセスがファイルを書き換えた後に owner が保存 → 409 → 注記(正しい動作)の文言確認。
//      注記が出た時、その保存は disk を上書きしない(owner の draft は disk に焼かれない)。
//  (c) 編集中の draft は、同じファイルへの外部書き換え(watcher が拾う)で失われないか ── これが実害の本丸。
//
// 実ファイルを作る e2e なので .ivy/gate.sh の外。ツリー根は使い捨て fixture に固定(window.IVY_ROOT を
// navigate 前に注入・e2e_tree と同型)── 素で開くと根が HOME になり人の HOME を触る。自前 ivy-serve を
// 別 port で立てる(:8090 の常駐には一切触れない)。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8097, DBG_PORT = 9358;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 使い捨て fixture 根 ── ~/.cache 配下(under_home を満たすが人のツリー根には出ない・e2e_tree と同じ)。
mkdirSync(join(homedir(), '.cache'), { recursive: true });
const ROOT = mkdtempSync(join(homedir(), '.cache', 'ivy-savetest-'));
const TARGET = join(ROOT, 'target.md');
writeFileSync(TARGET, '# initial\n');

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}
const evalJs = async (send, expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.result && r.result.exceptionDetails) throw new Error('eval: ' + JSON.stringify(r.result.exceptionDetails));
  if (r.exceptionDetails) throw new Error('eval: ' + (r.exceptionDetails.exception && r.exceptionDetails.exception.description || JSON.stringify(r.exceptionDetails)));
  return r.result && r.result.result && r.result.result.value;
};

// ページ側ヘルパ ── Monaco / fallback textarea のどちらでも同じ口で読み書きする editor 抽象と、
// アクティブな file タブ本体・注記(.ft-flash)の読取。
const HELPER = `
  window.__t = {
    ed(){
      if (window.monaco && window.monaco.editor && window.monaco.editor.getEditors && window.monaco.editor.getEditors().length){
        var e = window.monaco.editor.getEditors()[0];
        return { kind:'monaco', get(){ return e.getValue(); }, set(v){ e.setValue(v); } };
      }
      var ta = document.querySelector('.tab-body .md-edit');
      if (ta) return { kind:'ta', get(){ return ta.value; }, set(v){ ta.value=v; ta.dispatchEvent(new Event('input',{bubbles:true})); } };
      return null;
    },
    body(){
      var els = [].slice.call(document.querySelectorAll('.tab-body'));
      var has = (e)=> e.querySelector('.monaco-editor') || e.querySelector('.md-edit');
      return els.find(e=> e.offsetParent!==null && has(e)) || els.find(has);
    },
    flash(){
      var b = this.body(); if (!b) return null;
      var f = b.querySelector('.ft-flash'); if (!f) return null;
      return { text: f.textContent, warn: f.classList.contains('warn'), on: f.classList.contains('on') };
    },
    save(){ var b = this.body(); if (!b) return false;
      b.dispatchEvent(new KeyboardEvent('keydown',{key:'s',metaKey:true,bubbles:true})); return true; }
  };
  true;`;

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'save-'));
  let chrome, ok = false; const info = { steps: {} };
  try {
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/`); await r.arrayBuffer(); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws);
    await send('Page.enable'); await send('Runtime.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: `window.IVY_ROOT = ${JSON.stringify(ROOT)};` });
    await send('Page.navigate', { url: `http://127.0.0.1:${IVY_PORT}/workbench.html` });
    for (let i=0;i<60;i++){ const r = await send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.result && r.result.result.value === 'complete') break; await sleep(200); }
    await sleep(400);
    await evalJs(send, `window.__saveErrs=[]; window.addEventListener('error',e=>window.__saveErrs.push(String(e.message))); true`);
    await evalJs(send, HELPER);
    const helperOk = await evalJs(send, `typeof window.__t`);
    if (helperOk !== 'object') throw new Error('HELPER not installed: typeof window.__t = ' + helperOk);
    // headless の Monaco worker は解決も reject もせず固着する(実 Chrome では載る)。ここで検証するのは
    // doSave/注記/409/draft の配線であって Monaco 本体ではない ── その配線は fallback textarea でも Monaco でも
    // 同一(curVal/dirty/tab._draft を共有)。IvyMonaco.ready を reject させ、決定的に fallback textarea 経路
    // (.md-edit)へ倒して往復を測る(bugs 参照の loader は「失敗をキャッシュしない」ので副作用は残らない)。
    await evalJs(send, `window.IvyMonaco = { ready: function(){ return Promise.reject(new Error('e2e-force-fallback')); } }; true`);

    // 根の照合 ── IVY_ROOT の注入が効かないと workbench は HOME を開く。触る前に落とす。
    let stray = null;
    for (let i=0;i<40;i++){ stray = await evalJs(send, `(()=>{const rs=[].slice.call(document.querySelectorAll('#filesTree .tree-row[data-path]'));if(!rs.length)return 'PENDING';const s=rs.find(r=>!r.dataset.path.startsWith(${JSON.stringify(ROOT)}+'/')&&r.dataset.path!==${JSON.stringify(ROOT)});return s?s.dataset.path:'OK';})()`); if (stray === 'OK') break; await sleep(200); }
    if (stray !== 'OK') throw new Error('根が fixture に固定されていない: ' + stray);

    // target.md を編集モードで開く(_mode:'edit' ── md 既定の preview だと editor を作らない)。
    // owner が tree から開いて ⌘⇧V でソースへ切替えたのと同じ経路 = renderTabBody の /api/file fetch が _sha を張る。
    await evalJs(send, `window.ivyOpenTab({type:'md', title:'target.md', key:'file:'+${JSON.stringify(TARGET)}, path:${JSON.stringify(TARGET)}, name:'target.md', _mode:'edit'}); true`);
    let ready = false;
    for (let i=0;i<80;i++){ ready = await evalJs(send, `(()=>{const e=window.__t.ed();return !!e && e.get().indexOf('# initial')>=0;})()`); if (ready) break; await sleep(200); }
    if (!ready) throw new Error('editor が initial 内容を読み込まない');

    // ── (a) 自己保存 → 再保存。偽注記(自己エコー)が出ないこと ──
    await evalJs(send, `window.__t.ed().set('# edited by owner A'); true`);
    await evalJs(send, `window.__t.save(); true`);
    let fa1 = null; for (let i=0;i<40;i++){ fa1 = await evalJs(send, `window.__t.flash()`); if (fa1 && fa1.on) break; await sleep(150); }
    const diskA = readFileSync(TARGET, 'utf8');
    // 続けてもう一度保存(自己エコーがあれば 2 回目で 409 になる)。両保存とも注記は同一文言「保存した」なので
    // flash では 1 回目と区別できない ── disk が A2 に変わるまで待って save2 の成立を測り、その時点の flash が
    // 409(warn)でないことを見る。
    await evalJs(send, `window.__t.ed().set('# edited by owner A2'); true`);
    await sleep(150);
    await evalJs(send, `window.__t.save(); true`);
    let diskA2 = '';
    for (let i=0;i<40;i++){ diskA2 = readFileSync(TARGET, 'utf8'); if (diskA2 === '# edited by owner A2\n') break; await sleep(150); }
    const fa2 = await evalJs(send, `window.__t.flash()`);
    const aOk = fa1 && fa1.text === '保存した' && !fa1.warn && diskA === '# edited by owner A\n'
             && fa2 && fa2.text === '保存した' && !fa2.warn && diskA2 === '# edited by owner A2\n';
    info.steps.a = { flash1: fa1, disk1: diskA, flash2: fa2, disk2: diskA2, pass: aOk };

    // ── (b) 外部書換 → owner 保存 → 409 注記。保存は disk を上書きしない ──
    writeFileSync(TARGET, '# EXTERNAL WRITE by agent\n');   // agent 相当の外部書換
    await evalJs(send, `window.__t.ed().set('# owner tries to save B'); true`);
    await sleep(150);
    await evalJs(send, `window.__t.save(); true`);
    let fb = null; for (let i=0;i<40;i++){ fb = await evalJs(send, `window.__t.flash()`); if (fb && fb.on && fb.warn) break; await sleep(150); }
    const diskB = readFileSync(TARGET, 'utf8');
    const bOk = fb && fb.warn && /agent が触った/.test(fb.text) && diskB === '# EXTERNAL WRITE by agent\n';
    info.steps.b = { flash: fb, disk: diskB, pass: bOk };

    // ── (c) 編集中 draft が外部書換で失われないか(実害の本丸)── watcher が外部変更を拾っても editor draft は保つ ──
    // 同じ開いたままのタブに、未保存の編集中 draft を置く(owner が入力中の状態)。
    await evalJs(send, `window.__t.ed().set('# owner is mid-edit DRAFT-C'); true`);
    // 外部から同じファイルを書き換え + 別 marker を作る(watcher の live 反映を証明)
    writeFileSync(TARGET, '# EXTERNAL2 while owner edits\n');
    const marker = 'ext_marker_' + Date.now() + '.txt';
    writeFileSync(join(ROOT, marker), 'x\n');
    // watcher(1s間隔)+ 反映を待つ。この間、editor の draft は触られてはならない。
    let markerSeen = false;
    for (let i=0;i<40;i++){ markerSeen = await evalJs(send, `!!document.querySelector('#filesTree .tree-row[data-path=${JSON.stringify(join(ROOT, marker))}]')`); if (markerSeen) break; await sleep(200); }
    const draftAfter = await evalJs(send, `window.__t.ed().get()`);
    const cOk = markerSeen && draftAfter === '# owner is mid-edit DRAFT-C';
    info.steps.c = { markerSeen, draftAfter, pass: cOk };

    const errs = await evalJs(send, `window.__saveErrs`);
    info.errs = errs;
    ws.close();
    ok = aOk && bOk && cOk && (!errs || errs.length === 0);
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
    try { rmSync(ROOT, { recursive: true, force: true }); } catch {}
  }
  if (ok) { console.log('E2E SAVEFILE OK — (a)自己保存に偽注記なし/(b)外部書換→409「agent が触った?」注記+disk 非上書き/(c)編集中 draft は外部書換で失われない(watcher live)+ JS エラー0'); process.exit(0); }
  console.error('E2E SAVEFILE FAIL —', JSON.stringify(info, null, 2)); process.exit(1);
}
main().catch(e => { console.error('E2E SAVEFILE FAIL —', e.message); process.exit(1); });
