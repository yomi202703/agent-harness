// e2e: ivy-cursor 拡張本体の刺し層が Cursor(VS Code fork)の webview で生きるかを実 Cursor(CDP)で検証。
// view 表示 → 範囲選択 → 刺しカード → Queue で fixture の .ivy/<view>.strikes.md に現行形式
// (ヘッダ + `- [文:…] メモ: … ⟦…⟧`)の行が入ることを assert(刺しの一周が green のまま)。
//
// 実 Cursor を GUI で起こす(macOS に headless は無い)。使い捨ての --user-data-dir/--extensions-dir と
// tmpdir 起点の fixture root を使い、owner のプロファイル・実 strikes には一切触れない。IVY_POC_ROOT で
// 拡張を fixture root に差し、IVY_POC_AUTOOPEN で TreeView クリックを経ず決定的に view を開く(e2e_tree の IVY_ROOT 相当)。
//
// 経路: 段階2 で経路A(:8090 への絶対 fetch)は撤去済み ── adapter は /file・/save を経路B
// (postMessage + 拡張ホスト fs)一本で解決する。window.__ivyRoute が経路B の試行/成否(bTry/bOk/bFail)を
// 数える。書きは常に fixture(経路B)── 実 :8090・実 strikes には触れない。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CURSOR = '/Applications/Cursor.app/Contents/MacOS/Cursor';
const DBG_PORT = 9358;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ── 使い捨て fixture: <tmp>/root/.ivy/pocfix.html(canonical マーカーつき)+ 空 strikes ──
const base = mkdtempSync(join(tmpdir(), 'ivy-wvtest-'));
const ROOT = join(base, 'root');
const IVY = join(ROOT, '.ivy');
mkdirSync(IVY, { recursive: true });
// 拡張は <root>/templates/strike-layer.js を canonical として読む ── 実 canonical をコピーして差す。
mkdirSync(join(ROOT, 'templates'));
writeFileSync(join(ROOT, 'templates', 'strike-layer.js'), readFileSync(join(SKILL, 'templates', 'strike-layer.js'), 'utf8'));
const VIEW = 'pocfix.html';
const STRIKES_REL = '.ivy/pocfix.strikes.md';
const STRIKES_ABS = join(ROOT, STRIKES_REL);
writeFileSync(STRIKES_ABS, '');
// 最小 view: data-strikes を持つ main + 選択の的になるテキスト + 古い gen のマーカー領域
// (拡張が再展開して現 canon を注入する ── 展開が効くことも兼ねて古い gen を置く)。
writeFileSync(join(IVY, VIEW),
  '<!doctype html><html><head><meta charset="utf-8"><title>pocfix</title></head><body>\n' +
  '<main data-strikes="' + STRIKES_REL + '" data-strike-header="# 刺し — pocfix">\n' +
  '  <div data-k="§target" id="tgt">これは webview 刺しの的テキスト。ここを範囲選択して Queue する。</div>\n' +
  '</main>\n' +
  '<!-- ivy:strike-layer gen=1 -->\n<script>\n/* placeholder ── 拡張が現 canon で置換する */\n</script>\n<!-- /ivy:strike-layer -->\n' +
  '</body></html>');

// 空きプロファイル
const userData = join(base, 'user-data');
const extDir = join(base, 'extensions');
mkdirSync(userData, { recursive: true });
mkdirSync(extDir, { recursive: true });

// ── 最小 CDP クライアント(sessionId ルーティング + event listener 対応)──────────────────────────
//    webview 内容は index.html(OOPIF)の中の nested frame に載る ── flatten auto-attach で各 session の
//    Runtime.enable が全 execution context(nested frame 含む)を executionContextCreated で吐くので拾う。
function cdp(ws) {
  let id = 0; const pending = new Map(); const listeners = [];
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    else if (m.method) { for (const l of listeners) l(m); }
  });
  const send = (method, params = {}, sessionId) => new Promise((resolve) => {
    const mid = ++id; pending.set(mid, (m) => resolve(m.result || {}));
    const msg = { id: mid, method, params };
    if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });
  const on = (cb) => listeners.push(cb);
  return { send, on };
}

// webview 内で走らせる FLOW: main を待ち → 範囲選択 → mouseup で刺しカード → textarea 記入 → Queue。
const NOTE = 'これは webview PoC の刺し(経路B)';
const FLOW = `(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const errs = []; window.addEventListener('error', e => errs.push(String(e.message)));
  let main=null; for (let i=0;i<100;i++){ main=document.querySelector('main[data-strikes]'); if(main) break; await s(150); }
  if (!main) return {ok:false, step:'no main[data-strikes]', href:location.href, proto:location.protocol};
  const adapterRan = main.getAttribute('data-ivy-face')==='webview';
  const canonInjected = typeof window.__ivyRoute==='object';
  // 刺し層の初期ロード(/file)が済むまで待つ ── baseSha が入らないと save が 409/未実行になる
  await s(600);
  const tgt = document.getElementById('tgt');
  if (!tgt || !tgt.firstChild) return {ok:false, step:'no target text', adapterRan, canonInjected, errs};
  // 範囲選択 → mouseup(刺し層 document view の選択刺し経路)
  const range = document.createRange(); range.selectNodeContents(tgt);
  const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
  document.dispatchEvent(new MouseEvent('mouseup', {bubbles:true}));
  let card=null; for (let i=0;i<40;i++){ card=document.querySelector('.lv-card'); if(card) break; await s(100); }
  if (!card) return {ok:false, step:'no strike card after selection', adapterRan, canonInjected, errs};
  const ta = card.querySelector('textarea'); if(!ta) return {ok:false, step:'no textarea', errs};
  ta.value = ${JSON.stringify(NOTE)};
  const q = card.querySelector('button.q'); if(!q) return {ok:false, step:'no Queue button', errs};
  q.click();
  // save 完了待ち(経路B 成功で bOk が上がる)
  for (let i=0;i<50;i++){ if(window.__ivyRoute && window.__ivyRoute.bOk>0) break; await s(120); }
  await s(300);
  return {ok:true, adapterRan, canonInjected, route: window.__ivyRoute, errs};
})()`;

async function drive() {
  // browser 級エンドポイントを掴む(OOPIF webview は /json/list に出ないことがある ── Target.getTargets で拾う)
  let bres;
  for (let i=0;i<50;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json/version`); bres=await r.json(); if(bres.webSocketDebuggerUrl) break; } catch {} await sleep(300); }
  if (!bres || !bres.webSocketDebuggerUrl) throw new Error('no browser CDP endpoint (Cursor が debug port を開かなかった)');
  const ws = new WebSocket(bres.webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.addEventListener('open', r, {once:true}); ws.addEventListener('error', j, {once:true}); });
  const { send, on } = cdp(ws);

  // 各 session の execution context を溜める(nested frame の context もここに出る)。
  const contexts = []; const attached = new Set();
  on((m) => {
    if (m.method === 'Runtime.executionContextCreated') {
      const c = m.params.context;
      contexts.push({ sessionId: m.sessionId, contextId: c.id, origin: c.origin || '' });
    }
    if (m.method === 'Target.attachedToTarget') {
      const s = m.params.sessionId; if (attached.has(s)) return; attached.add(s);
      send('Runtime.enable', {}, s).catch(() => {});
      send('Target.setAutoAttach', { autoAttach: true, flatten: true, waitForDebuggerOnStart: false }, s).catch(() => {});
    }
  });
  await send('Target.setDiscoverTargets', { discover: true });
  await send('Target.setAutoAttach', { autoAttach: true, flatten: true, waitForDebuggerOnStart: false });

  // webview 内容(main[data-strikes] を持つ context)を全 context から探して FLOW を流す。
  let val=null, seenTargets=[];
  for (let attempt=0; attempt<50 && !val; attempt++){
    const { targetInfos } = await send('Target.getTargets');
    seenTargets = targetInfos.map(t=>({type:t.type, url:(t.url||'').slice(0,90)}));
    // vscode-webview / workbench page を明示 attach(auto-attach を取りこぼした時の保険)
    for (const t of targetInfos){
      if ((t.url||'').startsWith('vscode-webview://') || t.type==='page' || t.type==='iframe'){
        try { await send('Target.attachToTarget', { targetId: t.targetId, flatten: true }); } catch {}
      }
    }
    await sleep(400);
    for (const c of contexts.slice()){
      try {
        const probe = await send('Runtime.evaluate', { expression: '!!document.querySelector("main[data-strikes]")', returnByValue: true, contextId: c.contextId }, c.sessionId);
        if (!(probe.result && probe.result.value)) continue;
        const res = await send('Runtime.evaluate', { expression: FLOW, awaitPromise: true, returnByValue: true, contextId: c.contextId }, c.sessionId);
        val = res.result && res.result.value;
        if (val) break;
      } catch (e) { /* stale/wrong context ── 次へ */ }
    }
    if (!val) await sleep(400);
  }

  // ── live reload の実証: fixture view を disk で書き換え、拡張の FileSystemWatcher が開いている
  //    webview を render() し直すことを確かめる。reload 後の webview は新 execution context で走る
  //    ので、その context に一意マーカーが現れるまで待つ。
  let reloaded = null;
  if (val && val.ok) {
    const MARK = 'IVY-RELOAD-' + Date.now();
    const cur = readFileSync(join(IVY, VIEW), 'utf8');
    writeFileSync(join(IVY, VIEW), cur.replace('id="tgt"', 'id="tgt" data-reload="' + MARK + '"'));
    const nBefore = contexts.length;
    for (let i = 0; i < 40 && !reloaded; i++) {
      await sleep(300);
      for (const c of contexts.slice(nBefore)) {   // reload で新しく生まれた context だけ見る
        try {
          const probe = await send('Runtime.evaluate', {
            expression: 'var t=document.getElementById("tgt"); t && t.getAttribute("data-reload")',
            returnByValue: true, contextId: c.contextId }, c.sessionId);
          if (probe.result && probe.result.value === MARK) { reloaded = true; break; }
        } catch (e) { /* stale context ── 次へ */ }
      }
    }
    if (reloaded === null) reloaded = false;
  }

  ws.close();
  return { val, seenTargets, nContexts: contexts.length, reloaded };
}

async function main() {
  // Cursor を使い捨てプロファイルで起動(GUI 窓は出る ── macOS に headless は無い)。
  const cursor = spawn(CURSOR, [
    '--extensionDevelopmentPath=' + join(SKILL, 'extension'),
    '--user-data-dir=' + userData,
    '--extensions-dir=' + extDir,
    '--remote-debugging-port=' + DBG_PORT,
    '--no-sandbox', '--disable-workspace-trust', '--skip-release-notes', '--skip-welcome',
    '--disable-telemetry', '--new-window', ROOT,
  ], { stdio: 'ignore', env: Object.assign({}, process.env, {
    IVY_POC_ROOT: ROOT, IVY_POC_AUTOOPEN: VIEW,
  }) });

  let out = null;
  try {
    out = await drive();
  } catch (e) {
    out = { error: e.message };
  }
  // 後始末 ── Cursor を確実に終了(使い捨てなので SIGKILL)
  try { cursor.kill('SIGKILL'); } catch {}
  await sleep(500);
  try { execSync(`pkill -f ${JSON.stringify('user-data-dir=' + userData)} 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}

  const strikes = existsSync(STRIKES_ABS) ? readFileSync(STRIKES_ABS, 'utf8') : '';
  const wrote = /^- \[文:[^\]]+\] メモ: /m.test(strikes);
  const val = out && out.val;
  const reloaded = out && out.reloaded;
  const ok = !!(val && val.ok && val.adapterRan && val.canonInjected && wrote && (!val.errs || val.errs.length === 0) && reloaded);

  console.log('── e2e_webview 実測 ──');
  console.log('FLOW result:', JSON.stringify(val || out, null, 2));
  console.log('__ivyRoute:', JSON.stringify(val && val.route));
  console.log('live reload(html 変更 → webview 再構築):', reloaded);
  console.log('strikes file:\n' + strikes);
  if (out && out.seenTargets && !ok) console.log('CDP targets seen:', JSON.stringify(out.seenTargets, null, 2));

  return ok;
}

// 後始末は main 内で済ませ、fixture の削除と exit は try/finally の外(residue_lint: EXIT_SKIPS_CLEANUP 回避)
let ok = false, err = null;
try { ok = await main(); } catch (e) { err = e; }
try { rmSync(base, { recursive: true, force: true }); } catch {}
if (err) { console.error('E2E WEBVIEW FAIL —', err.stack || err.message); process.exit(1); }
if (ok) { console.log('E2E WEBVIEW OK — Cursor webview で 表示/adapter/canon 注入/範囲選択→カード→Queue→経路B で strikes に現行形式の行 + html 変更で live reload'); process.exit(0); }
console.error('E2E WEBVIEW FAIL — 上の実測を参照(経路/フレーム/errs)'); process.exit(1);
