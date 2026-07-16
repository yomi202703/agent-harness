// bench: md 編集タブ(Monaco)の打鍵レイテンシ再現測定。実 Chrome(CDP)+ 自前 ivy-serve(別 port)。
// owner 報告「md 編集タブが異様にラグい」の原因を実測でランク付けするための器(T8)。
// gate 外 ── 実サーバ + 実 Chrome を自前で立て、使い捨て fixture の 50 行 md を Monaco で開いて打鍵する。
//
//   使い方:  node skills/ivy/tests/bench_keylag.mjs
//   任意:    IVY_KEYLAG_BURN=1  ... 打鍵中に別プロセスで CPU を焼く(OS 競合の模擬 ── 別コアに逃げるので弱い)
//            IVY_KEYLAG_HOG=1   ... 打鍵中に「同じ renderer の main thread」を周期的に固める(真の主因の模擬)。
//                                   ivy-term.js:166 が名指す「端末の連続再描画が main を固める」= 打鍵ラグ、を
//                                   その源(xterm)に依らず main-thread 競合そのものとして再現する反証。
//            IVY_KEYLAG_KEYS=60 ... 打鍵数(既定 60)
//
// 測るもの(Event Timing API + longtask + rAF):
//   - keydown/input の processing(同期ディスパッチ)と、event 全体の duration(処理+描画)。
//   - 打鍵バースト中の longtask 件数/最悪値。
//   - onDidChangeModelContent → 次 paint までの実測(rAF 差分)。
// :8090 は一切触らない ── 別 port + 使い捨て fixture 根 + 使い捨て Chrome profile。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8097, DBG_PORT = 9358;
const KEYS = parseInt(process.env.IVY_KEYLAG_KEYS || '60', 10);
const BURN = process.env.IVY_KEYLAG_BURN === '1';
const HOG = process.env.IVY_KEYLAG_HOG === '1';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 使い捨て fixture 根(under_home を満たすため ~/.cache 配下 ── e2e_tree と同じ作法)。
mkdirSync(join(homedir(), '.cache'), { recursive: true });
const ROOT = mkdtempSync(join(homedir(), '.cache', 'ivy-keylag-'));
// owner の ivy-lean.md と同規模の ~50 行 md。中身は打鍵の的でしかないので中立なダミー。
const lines = [];
lines.push('# lean bench fixture');
lines.push('');
for (let i = 1; i <= 46; i++) lines.push(`- 項目 ${i}: これは打鍵レイテンシ測定用のダミー行 ${i} です。`);
lines.push('');
lines.push('末尾。');
const MDPATH = join(ROOT, 'ivy-lean-bench.md');
writeFileSync(MDPATH, lines.join('\n') + '\n');

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}

// ページ内に観測器を仕込む(Event Timing + longtask + change→paint)。打鍵前に呼ぶ。
const INSTALL = `(() => {
  window.__kl = { events: [], longtasks: [], changePaint: [], t0: performance.now() };
  const kl = window.__kl;
  try {
    new PerformanceObserver((l) => { l.getEntries().forEach((e) => {
      if (e.name === 'keydown' || e.name === 'input' || e.name === 'keypress') {
        kl.events.push({ name: e.name,
          inputDelay: e.processingStart - e.startTime,
          processing: e.processingEnd - e.processingStart,
          duration: e.duration });
      }
    }); }).observe({ type: 'event', durationThreshold: 0, buffered: true });
  } catch (e) { kl.eventErr = String(e); }
  try {
    new PerformanceObserver((l) => { l.getEntries().forEach((e) => kl.longtasks.push(e.duration)); })
      .observe({ entryTypes: ['longtask'] });
  } catch (e) { kl.ltErr = String(e); }
  // change→paint: Monaco の model 変更を 1つ拾い、requestAnimationFrame で次 paint までを測る。
  try {
    const ms = (window.monaco && window.monaco.editor && window.monaco.editor.getModels()) || [];
    if (ms.length) {
      ms[0].onDidChangeContent(() => {
        const t = performance.now();
        requestAnimationFrame(() => { requestAnimationFrame(() => { kl.changePaint.push(performance.now() - t); }); });
      });
    }
  } catch (e) { kl.cpErr = String(e); }
  return { ok: true, models: (window.monaco && window.monaco.editor && window.monaco.editor.getModels().length) || 0 };
})()`;

const REPORT = `(() => {
  const kl = window.__kl || {};
  const pct = (arr, p) => { if (!arr.length) return null; const s = arr.slice().sort((a,b)=>a-b); return s[Math.min(s.length-1, Math.floor(p*s.length))]; };
  const stat = (arr) => ({ n: arr.length, med: pct(arr, 0.5), p95: pct(arr, 0.95), max: arr.length ? Math.max(...arr) : null });
  const keydown = kl.events.filter(e => e.name === 'keydown');
  const input = kl.events.filter(e => e.name === 'input');
  return {
    keydownProc: stat(keydown.map(e => e.processing)),
    keydownDur: stat(keydown.map(e => e.duration)),
    inputProc: stat(input.map(e => e.processing)),
    inputDur: stat(input.map(e => e.duration)),
    inputDelay: stat(kl.events.map(e => e.inputDelay)),
    changePaint: stat(kl.changePaint || []),
    longtasks: { n: (kl.longtasks||[]).length, max: (kl.longtasks||[]).length ? Math.max(...kl.longtasks) : null,
                 total: (kl.longtasks||[]).reduce((a,b)=>a+b,0) },
    errs: [kl.eventErr, kl.ltErr, kl.cpErr].filter(Boolean)
  };
})()`;

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'keylag-'));
  let chrome, burner = null, val = null;
  try {
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/`); await r.arrayBuffer(); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', '--disable-gpu', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws);
    await send('Page.enable'); await send('Runtime.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: `window.IVY_ROOT = ${JSON.stringify(ROOT)};` });
    await send('Page.navigate', { url: `http://127.0.0.1:${IVY_PORT}/workbench.html` });
    for (let i=0;i<60;i++){ const r = await send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result?.result?.value === 'complete') break; await sleep(200); }
    await sleep(500);

    // md を開いて edit モードへ(Monaco を確実に mount)。既定は preview なので ⌘⇧V 相当の setMode('edit')。
    await send('Runtime.evaluate', { expression: `window.ivyOpenTab({type:'md', path:${JSON.stringify(MDPATH)}, name:'ivy-lean-bench.md', title:'ivy-lean-bench.md', key:'file:'+${JSON.stringify(MDPATH)}}), true`, returnByValue: true });
    await sleep(600);
    // edit モードへ: トグルチップを押す(preview→edit)。Monaco 生成を待つ。
    await send('Runtime.evaluate', { expression: `(() => { const b=document.querySelector('.ft-toggle'); if(b) b.click(); return !!b; })()`, returnByValue: true });
    let mounted = false;
    for (let i=0;i<60;i++){ const r = await send('Runtime.evaluate', { expression: `document.querySelectorAll('.monaco-editor').length > 0`, returnByValue: true }); if (r.result?.result?.value) { mounted = true; break; } await sleep(200); }
    if (!mounted) throw new Error('Monaco not mounted');
    await sleep(600);

    // 観測器を仕込む → editor に focus → 打鍵。
    const inst = await send('Runtime.evaluate', { expression: INSTALL, returnByValue: true });
    // カーソルをファイル末尾に置いて focus(Monaco の textarea へ実キーが入る)。
    await send('Runtime.evaluate', { expression: `(() => { const ed = (window.monaco.editor.getEditors&&window.monaco.editor.getEditors()[0]); if(ed){ ed.focus(); const m=ed.getModel(); ed.setPosition({lineNumber:m.getLineCount(), column:1}); } return true; })()`, returnByValue: true });
    await sleep(200);

    if (BURN) {
      // 反証(弱): 打鍵中だけ別プロセスで CPU を焼く(OS 競合の模擬)。別コアに逃げるので renderer は starve しにくい。
      burner = spawn('node', ['-e', 'const end=Date.now()+3000; const w=()=>{ let x=0; for(let i=0;i<5e7;i++) x+=i; if(Date.now()<end) setImmediate(w); }; for(let k=0;k<4;k++) w();'], { stdio: 'ignore' });
    }
    if (HOG) {
      // 反証(真の主因): 打鍵中だけ「このページの main thread」を周期的に固める。setInterval で ~28ms の
      // 同期ビジーを ~45ms 毎に走らせる ── 端末の連続再描画が main を占有する状況(ivy-term.js:166)を、
      // 源に依らず「同一 renderer の main-thread 競合」そのものとして再現する。打鍵完了で自動停止。
      await send('Runtime.evaluate', { expression: `(() => { window.__hog = setInterval(() => { const t = performance.now(); while (performance.now() - t < 28) {} }, 45); return true; })()`, returnByValue: true });
    }

    // 実キーを 1文字ずつ dispatch(rawKeyDown + char + keyUp)。~40ms 間隔 = 人の速い連打。
    const CH = 'abcdefghijklmnopqrstuvwxyz ';
    for (let i=0;i<KEYS;i++){
      const c = CH[i % CH.length];
      const code = c === ' ' ? 'Space' : 'Key' + c.toUpperCase();
      await send('Input.dispatchKeyEvent', { type: 'keyDown', text: c, key: c, code, windowsVirtualKeyCode: c === ' ' ? 32 : c.toUpperCase().charCodeAt(0) });
      await send('Input.dispatchKeyEvent', { type: 'keyUp', key: c, code });
      await sleep(40);
    }
    if (HOG) await send('Runtime.evaluate', { expression: `(clearInterval(window.__hog), true)`, returnByValue: true });
    await sleep(800);
    const rep = await send('Runtime.evaluate', { expression: REPORT, returnByValue: true });
    val = rep.result?.result?.value;
    val._install = inst.result?.result?.value;
    val._mode = HOG ? 'hog(main-thread)' : (BURN ? 'burn(cross-process)' : 'quiet');
    ws.close();
  } finally {
    try { burner && burner.kill('SIGKILL'); } catch {}
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
    try { rmSync(ROOT, { recursive: true, force: true }); } catch {}
  }
  console.log('BENCH KEYLAG [' + (val?._mode || (HOG ? 'hog' : BURN ? 'burn' : 'quiet')) + '] — keys=' + KEYS);
  console.log(JSON.stringify(val, null, 2));
  // 目安の green: keydown processing の p95 < 16ms(1 フレーム内)。あくまで参考 ── gate ではない。
  const p95 = val?.keydownProc?.p95;
  console.log(p95 != null ? `keydown processing p95 = ${p95.toFixed(1)}ms  (< 16ms なら打鍵経路は健康)` : 'no keydown events observed');
  process.exit(0);
}
main().catch(e => { console.error('BENCH KEYLAG ERROR —', e.stack || e.message); process.exit(1); });
